#pip install psycopg2-binary
#pip install python-dotenv
#pip install pandas
#pip install sqlalchemy
#pip install openpyxl
#pip freeze > requirements.txt

import psycopg2
from dotenv import load_dotenv
import os
import pandas as pd
from datetime import datetime
import shutil

load_dotenv()

try: 
    connection = psycopg2.connect(
    dbname="postgres",
    user=os.getenv("DATABASE_USER"),
    password=os.getenv("DATABASE_PASSWORD"),
    host="localhost",
    port="5432"
    )
    cursor = connection.cursor()
except Exception as e:
    print(f'Ошибка: {e}') 

dsn = "postgresql://{user}:{password}@localhost:5432/postgres".format( 
    user=os.getenv("DATABASE_USER"),
    password=os.getenv("DATABASE_PASSWORD") 
)

def transactions2sql(path, table_name='stg_transactions'):
    df = pd.read_csv(path, sep=';', decimal=',')
    df.to_sql(name=table_name, con=dsn, schema='mipt_project', if_exists='replace', index=False)
    connection.commit()

def alter_stg_transactions():
    cursor.execute("""
        ALTER TABLE mipt_project.stg_transactions
        ALTER COLUMN transaction_date TYPE timestamp
        USING transaction_date::timestamp
    """)
    connection.commit()

def terminals2sql(path, table_name='stg_terminals'):
    df = pd.read_excel(path, sheet_name='terminals')
    df.to_sql(name=table_name, con=dsn, schema='mipt_project', if_exists='replace', index=False)
    connection.commit()

def blacklist2sql(path, table_name='stg_passport_blacklist'):
    df = pd.read_excel(path, sheet_name='blacklist')
    df.to_sql(name=table_name, con=dsn, schema='mipt_project', if_exists='replace', index=False)
    connection.commit()

def create_dwh_fact_transactions():
    cursor.execute("""
        CREATE TABLE if not exists mipt_project.dwh_fact_transactions(
            trans_id varchar (28) PRIMARY KEY,
            trans_date text,
            card_num varchar (28),
            oper_type varchar (28),
            amt decimal (18, 2),
            oper_result varchar (28),
            terminal varchar (28)
        )
    """)
    connection.commit()

def load_dwh_fact_transactions():
    cursor.execute("""
        INSERT INTO mipt_project.dwh_fact_transactions(
            trans_id,
            trans_date,
            card_num,
            oper_type,
            amt,
            oper_result,
            terminal
            )
        SELECT
            transaction_id,
            transaction_date,
            card_num,
            oper_type,
            amount,
            oper_result,
            terminal
        FROM mipt_project.stg_transactions
        ON CONFLICT (trans_id) DO NOTHING
    """)
    rows_loaded = cursor.rowcount
    connection.commit()
    return rows_loaded

def create_dwh_fact_passport_blacklist():
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mipt_project.dwh_fact_passport_blacklist(
            passport_num VARCHAR(28),
            entry_dt DATE,
            effective_from TIMESTAMP NOT NULL,
            effective_to TIMESTAMP NOT NULL
                DEFAULT '5999-12-31 23:59:59'::timestamp,
            PRIMARY KEY (passport_num, entry_dt)
        )
    """)
    connection.commit()

def load_dwh_fact_passport_blacklist(file_dt):
    cursor.execute("""
        INSERT INTO mipt_project.dwh_fact_passport_blacklist(
            passport_num,
            entry_dt,
            effective_from, 
            effective_to
            )
        SELECT
            passport,
            date,
            %s::timestamp, 
            '5999-12-31 23:59:59'::timestamp
        FROM mipt_project.stg_passport_blacklist
        ON CONFLICT (passport_num, entry_dt) DO NOTHING
    """, (file_dt,))
    rows_loaded = cursor.rowcount
    connection.commit()
    return rows_loaded

def create_dwh_dim_client_hist():
    cursor.execute("""
        DROP TABLE IF EXISTS mipt_project.dwh_dim_client_hist;
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mipt_project.dwh_dim_client_hist(
            client_hist_id VARCHAR(128) PRIMARY KEY,
            client_id VARCHAR(20) NOT NULL,
            last_name VARCHAR(100),
            first_name VARCHAR(100),
            patronymic VARCHAR(100),
            date_of_birth DATE,
            passport_num VARCHAR(20),
            passport_valid_to DATE,
            phone VARCHAR(20),
            effective_from TIMESTAMP NOT NULL,
            effective_to TIMESTAMP NOT NULL,
            deleted_flg INTEGER DEFAULT 0
        )
    """)
    connection.commit()

def load_dwh_dim_client_hist():
    cursor.execute("""
        INSERT INTO mipt_project.dwh_dim_client_hist (
            client_hist_id,
            client_id,
            last_name,
            first_name,
            patronymic,
            date_of_birth,
            passport_num,
            passport_valid_to,
            phone,
            effective_from,
            effective_to,
            deleted_flg
        )
        SELECT
            client_id || '_HIST',
            client_id,
            last_name,
            first_name,
            patronymic,
            date_of_birth,
            passport_num,
            passport_valid_to,
            phone,
            '1900-01-01',
            '5999-12-31 23:59:59',
            0
        FROM mipt_project.clients
        ON CONFLICT (client_hist_id) DO NOTHING
    """)
    
    connection.commit()

def create_dwh_dim_account_hist():
    cursor.execute("""
        DROP TABLE IF EXISTS mipt_project.dwh_dim_account_hist;
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mipt_project.dwh_dim_account_hist(
            account_hist_id VARCHAR(128) PRIMARY KEY,
            account_num VARCHAR(128) NOT NULL,
            valid_to DATE,
            client VARCHAR(128),
            effective_from TIMESTAMP NOT NULL,
            effective_to TIMESTAMP NOT NULL,
            deleted_flg INTEGER DEFAULT 0
        )
    """)
    connection.commit()

def load_dwh_dim_account_hist():
    cursor.execute("""
        INSERT INTO mipt_project.dwh_dim_account_hist (
            account_hist_id,
            account_num,
            valid_to,
            client,
            effective_from,
            effective_to,
            deleted_flg
        )
        SELECT
            account || '_HIST',
            account,
            valid_to,
            client,
            '1900-01-01',
            '5999-12-31 23:59:59',
            0
        FROM mipt_project.accounts
        ON CONFLICT (account_hist_id) DO NOTHING
    """)
    connection.commit()

def create_dwh_dim_card_hist():
    cursor.execute("""
        DROP TABLE IF EXISTS mipt_project.dwh_dim_card_hist;
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mipt_project.dwh_dim_card_hist(
            card_hist_id VARCHAR(128) PRIMARY KEY,
            card_num VARCHAR(128) NOT NULL,
            account_num VARCHAR(128),
            effective_from TIMESTAMP NOT NULL,
            effective_to TIMESTAMP NOT NULL,
            deleted_flg INTEGER DEFAULT 0
        )
    """)
    connection.commit()

def load_dwh_dim_card_hist():
    cursor.execute("""
        INSERT INTO mipt_project.dwh_dim_card_hist (
            card_hist_id,
            card_num,
            account_num,
            effective_from,
            effective_to,
            deleted_flg
        )
        SELECT
            card_num || '_HIST',
            card_num,
            account,
            '1900-01-01',
            '5999-12-31 23:59:59',
            0
        FROM mipt_project.cards
        ON CONFLICT (card_hist_id) DO NOTHING
    """)
    
    connection.commit()

def create_dwh_dim_terminal_hist():
    cursor.execute("""
        CREATE TABLE if not exists mipt_project.dwh_dim_terminal_hist(
            terminal_hist_id varchar (128) primary key,
            terminal_id varchar (20),
            terminal_type varchar (20),
            terminal_city varchar (128),
            terminal_address varchar (256),
            effective_from timestamp DEFAULT current_timestamp,
            effective_to timestamp DEFAULT ('5999-12-31 23:59:59'::timestamp),
            deleted_flg integer DEFAULT 0
        )
    """)
    connection.commit()

def load_dwh_dim_terminal_hist(file_dt):
    cursor.execute("""
        UPDATE mipt_project.dwh_dim_terminal_hist AS old
        SET
            effective_to = %s::timestamp,
            deleted_flg = 0
        FROM mipt_project.stg_terminals AS new
        WHERE old.terminal_id = new.terminal_id
          AND old.effective_to = '5999-12-31 23:59:59'
          AND old.deleted_flg = 0

          AND (
                old.terminal_type IS DISTINCT FROM new.terminal_type
                OR old.terminal_city IS DISTINCT FROM new.terminal_city
                OR old.terminal_address IS DISTINCT FROM new.terminal_address
          )
    """, (file_dt,))

    cursor.execute("""
        INSERT INTO mipt_project.dwh_dim_terminal_hist (
            terminal_hist_id,
            terminal_id,
            terminal_type,
            terminal_city,
            terminal_address,
            effective_from,
            effective_to,
            deleted_flg
        )

        SELECT
            new.terminal_id
                || '_'
                || %s::text,

            new.terminal_id,
            new.terminal_type,
            new.terminal_city,
            new.terminal_address,

            %s::timestamp,

            '5999-12-31 23:59:59'::timestamp,

            0

        FROM mipt_project.stg_terminals AS new

        LEFT JOIN mipt_project.dwh_dim_terminal_hist AS old
            ON old.terminal_id = new.terminal_id
            AND old.effective_to = '5999-12-31 23:59:59'
            AND old.deleted_flg = 0

        WHERE
            old.terminal_id IS NULL

            OR old.terminal_type IS DISTINCT FROM new.terminal_type

            OR old.terminal_city IS DISTINCT FROM new.terminal_city

            OR old.terminal_address IS DISTINCT FROM new.terminal_address

    """, (file_dt, file_dt))

    rows_loaded = cursor.rowcount
    connection.commit()
    return rows_loaded

def drop_stg_tables():
    cursor.execute('drop table if exists mipt_project.stg_transactions')
    cursor.execute('drop table if exists mipt_project.STG_TERMINALS')
    cursor.execute('drop table if exists mipt_project.STG_PASSPORT_BLACKLIST')
    
    connection.commit()

# --- Архивация ---

def archive_file(file_path):
    file_name = os.path.basename(file_path)
    archive_dir = 'archive'
    os.makedirs(archive_dir, exist_ok=True)
    backup_name = file_name + '.backup'
    backup_path = os.path.join(
        archive_dir,
        backup_name
    )
    shutil.move(
        file_path,
        backup_path
    )

def create_meta_load():
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mipt_project.meta_load (
            load_id BIGSERIAL PRIMARY KEY,
            file_name VARCHAR(255) NOT NULL,
            file_type VARCHAR(50) NOT NULL,
            file_dt DATE NOT NULL,
            start_dt TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            end_dt TIMESTAMP,
            status VARCHAR(20) NOT NULL,
            rows_loaded INTEGER DEFAULT 0,
            error_message TEXT
        )
    """)
    connection.commit()

def start_load(file_name, file_type, file_dt):
    cursor.execute("""
        INSERT INTO mipt_project.meta_load(
            file_name,
            file_type,
            file_dt,
            status
        )
        VALUES (%s, %s, %s, 'STARTED')
        RETURNING load_id
    """, (
        file_name,
        file_type,
        file_dt
    ))
    load_id = cursor.fetchone()[0]
    connection.commit()
    return load_id

def process_passport_blacklist(file_path):
    file_name = file_path.split('/')[-1]
    file_dt = datetime.strptime(
        file_name.split('_')[-1].replace('.xlsx', ''),'%d%m%Y'
        ).date()
 
    load_id = None
    
    try:
        load_id = start_load(
            file_name,
            'passport_blacklist',
            file_dt
        )
        blacklist2sql(file_path)
        rows_loaded = load_dwh_fact_passport_blacklist(file_dt)
        finish_load(
            load_id,
            rows_loaded
        )
        archive_file(file_path)

    except Exception as error:

        if load_id is not None:
            error_load(load_id, error)
        raise

def process_transactions(file_path):
    file_name = file_path.split('/')[-1]
    file_dt = datetime.strptime(
        file_name.split('_')[-1].replace('.txt', ''),'%d%m%Y'
        ).date()
 
    load_id = None
    
    try:
        load_id = start_load(
            file_name,
            'transactions',
            file_dt
        )
        transactions2sql(file_path)
        alter_stg_transactions()
        rows_loaded = load_dwh_fact_transactions()
        finish_load(
            load_id,
            rows_loaded
        )
        archive_file(file_path)

    except Exception as error:

        if load_id is not None:
            error_load(load_id, error)
        raise

def process_terminals(file_path):
    file_name = os.path.basename(file_path)
    file_dt = datetime.strptime(
        file_name.split('_')[-1].replace('.xlsx', ''),
        '%d%m%Y'
    ).date()
    load_id = None
    try:
        load_id = start_load(
            file_name,
            'terminals',
            file_dt
        )
        terminals2sql(file_path)
        rows_loaded = load_dwh_dim_terminal_hist(file_dt)
        finish_load(
            load_id,
            rows_loaded
        )
        archive_file(file_path)
    except Exception as error:
        if load_id is not None:
            error_load(load_id, error)
        raise


def finish_load(load_id, rows_loaded):
    cursor.execute("""
        UPDATE mipt_project.meta_load
        SET
            end_dt = CURRENT_TIMESTAMP,
            status = 'SUCCESS',
            rows_loaded = %s
        WHERE load_id = %s
    """, (
        rows_loaded,
        load_id
    ))
    connection.commit()

def error_load(load_id, error_message):
    cursor.execute("""
        UPDATE mipt_project.meta_load
        SET
            end_dt = CURRENT_TIMESTAMP,
            status = 'ERROR',
            error_message = %s
        WHERE load_id = %s
    """, (
        str(error_message),
        load_id
        ))
    connection.commit()

create_meta_load()

# --- Витрина отчетности по мошенническим операциям ---

def create_rep_fraud():
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mipt_project.rep_fraud(
            event_dt TIMESTAMP,
            trans_id VARCHAR(28),
            passport VARCHAR(20),
            fio VARCHAR(300),
            phone VARCHAR(20),
            event_type VARCHAR(200),
            report_dt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (trans_id, event_type)
        )
    """)
    connection.commit()

def load_fraud_report(report_dt=None):

    if report_dt is None:
        report_dt = datetime.now()

# --- Операции в разных городах в течение одного часа ---
    cursor.execute("""
        INSERT INTO mipt_project.rep_fraud (
            event_dt,
            trans_id,
            passport,
            fio,
            phone,
            event_type,
            report_dt
        )
        SELECT DISTINCT
            t1.trans_date::timestamp AS event_dt,
            t1.trans_id,
            c.passport_num AS passport,
            CONCAT(
                c.last_name, ' ',
                c.first_name, ' ',
                COALESCE(c.patronymic, '')
            ) AS fio,
            c.phone,
            'Операции в разных городах в течение 1 часа'
                AS event_type,
            %s::timestamp AS report_dt
        FROM mipt_project.dwh_fact_transactions t1

        JOIN mipt_project.dwh_dim_card_hist card
            ON t1.card_num = card.card_num
            AND t1.trans_date::timestamp >= card.effective_from
            AND t1.trans_date::timestamp < card.effective_to

        JOIN mipt_project.dwh_dim_account_hist acc
            ON card.account_num = acc.account_num
            AND t1.trans_date::timestamp >= acc.effective_from
            AND t1.trans_date::timestamp < acc.effective_to

        JOIN mipt_project.dwh_dim_client_hist c
            ON acc.client = c.client_id
            AND t1.trans_date::timestamp >= c.effective_from
            AND t1.trans_date::timestamp < c.effective_to

        JOIN mipt_project.dwh_dim_terminal_hist term1
            ON t1.terminal = term1.terminal_id
            AND t1.trans_date::timestamp >= term1.effective_from
            AND t1.trans_date::timestamp < term1.effective_to

        JOIN mipt_project.dwh_fact_transactions t2
            ON t1.card_num = t2.card_num
            AND t1.trans_id <> t2.trans_id

        JOIN mipt_project.dwh_dim_terminal_hist term2
            ON t2.terminal = term2.terminal_id
            AND t2.trans_date::timestamp >= term2.effective_from
            AND t2.trans_date::timestamp < term2.effective_to

        WHERE
            term1.terminal_city <> term2.terminal_city

            AND ABS(
                EXTRACT(
                    EPOCH FROM (
                        t1.trans_date::timestamp -
                        t2.trans_date::timestamp
                    )
                )
            ) <= 3600

        ON CONFLICT (trans_id, event_type) DO NOTHING
    """, (report_dt,))

    city_rows = cursor.rowcount

def print_rep_fraud():
    cursor.execute("""
        SELECT
            event_dt,
            trans_id,
            passport,
            fio,
            phone,
            event_type,
            report_dt
        FROM mipt_project.rep_fraud
        ORDER BY event_dt, trans_id
    """)

    rows = cursor.fetchall()

    print("\n" + "=" * 120)
    print("ОТЧЕТ ПО МОШЕННИЧЕСКИМ ОПЕРАЦИЯМ")
    print("=" * 120)

    if not rows:
        print("Мошеннических операций не найдено.")
    else:
        for row in rows:
            print(
                f"Дата операции: {row[0]} | "
                f"ID транзакции: {row[1]} | "
                f"Паспорт: {row[2]} | "
                f"ФИО: {row[3]} | "
                f"Телефон: {row[4]} | "
                f"Тип: {row[5]} | "
                f"Дата отчета: {row[6]}"
            )

    print("=" * 120)
    print(f"Всего записей: {len(rows)}")

# --- Создание таблиц фактов --- 

create_dwh_fact_transactions()
create_dwh_fact_passport_blacklist()

# --- Загрузка данных в таблицы фактов --- 
process_transactions('data/transactions_02032021.txt')
process_passport_blacklist('data/passport_blacklist_02032021.xlsx')


# --- Создание таблиц для DWH ---

create_dwh_dim_client_hist()
create_dwh_dim_account_hist()
create_dwh_dim_card_hist()
create_dwh_dim_terminal_hist()

# --- Загрузка данных в таблицы DWH ---

load_dwh_dim_client_hist()
load_dwh_dim_account_hist()
load_dwh_dim_card_hist()
process_terminals('data/terminals_02032021.xlsx')


# --- Удаление временных таблиц ---

drop_stg_tables()

# --- Запуск отчета ---

create_rep_fraud()
load_fraud_report()
print_rep_fraud()

cursor.close()
connection.close()
