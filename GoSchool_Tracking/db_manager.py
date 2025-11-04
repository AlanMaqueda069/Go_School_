import mysql.connector, time, config
from werkzeug.security import generate_password_hash

SCHEMA_SQL = """CREATE TABLE IF NOT EXISTS students (id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(200), dob DATE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS drivers (id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(200), phone VARCHAR(100), created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS vehicles (id INT AUTO_INCREMENT PRIMARY KEY, plate VARCHAR(50), model VARCHAR(100), created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS routes (id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(200), description TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS locations (id INT AUTO_INCREMENT PRIMARY KEY, owner VARCHAR(200), lat DOUBLE, lon DOUBLE, ts BIGINT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS attendance (id INT AUTO_INCREMENT PRIMARY KEY, student_id INT, event_type VARCHAR(50), ts BIGINT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);"""

GLOBAL_SCHEMA_SQL = """CREATE TABLE IF NOT EXISTS tenants (id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(200) NOT NULL, db_name VARCHAR(200) NOT NULL UNIQUE, admin_email VARCHAR(200) NOT NULL UNIQUE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS users (id INT AUTO_INCREMENT PRIMARY KEY, tenant_id INT, name VARCHAR(200) NOT NULL, email VARCHAR(200) NOT NULL UNIQUE, password_hash VARCHAR(500) NOT NULL, role VARCHAR(50) NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE);"""

def get_root_conn(database=None):
    cfg = {'host': config.MYSQL_HOST, 'port': config.MYSQL_PORT, 'user': config.MYSQL_USER, 'password': config.MYSQL_PASSWORD, 'autocommit': True}
    if database:
        cfg['database'] = database
    return mysql.connector.connect(**cfg)

def ensure_master_db():
    cnx = get_root_conn()
    cur = cnx.cursor()
    try:
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{config.MASTER_DB}` DEFAULT CHARACTER SET 'utf8mb4'")
    finally:
        cur.close(); cnx.close()
    cnx = get_root_conn(config.MASTER_DB)
    cur = cnx.cursor()
    for stmt in GLOBAL_SCHEMA_SQL.split(';'):
        s = stmt.strip()
        if s:
            cur.execute(s + ';')
    cur.close(); cnx.close()

def tenant_db_name_from(tenant_name):
    safe = ''.join(c if c.isalnum() or c=='_' else '_' for c in tenant_name.lower()).strip('_')
    suffix = int(time.time())
    dbname = f"go_school_{safe}_{suffix}"
    return dbname[:63]

def create_tenant(tenant_name, admin_name, admin_email, admin_password):
    ensure_master_db()
    master = get_root_conn(config.MASTER_DB)
    cur = master.cursor()
    db_name = tenant_db_name_from(tenant_name)
    cur.execute(f"CREATE DATABASE `{db_name}` DEFAULT CHARACTER SET 'utf8mb4'")
    tenant_cnx = get_root_conn(db_name)
    tcur = tenant_cnx.cursor()
    for stmt in SCHEMA_SQL.split(';'):
        s = stmt.strip()
        if s:
            tcur.execute(s + ';')
    tcur.close(); tenant_cnx.close()
    cur.execute('INSERT INTO tenants (name, db_name, admin_email) VALUES (%s,%s,%s)', (tenant_name, db_name, admin_email))
    tenant_id = cur.lastrowid
    password_hash = generate_password_hash(admin_password)
    cur.execute('INSERT INTO users (tenant_id, name, email, password_hash, role) VALUES (%s,%s,%s,%s,%s)', (tenant_id, admin_name, admin_email, password_hash, 'admin'))
    master.commit()
    cur.close(); master.close()
    return {'tenant_id': tenant_id, 'db_name': db_name}

def get_tenant_db_name_by_email(email):
    ensure_master_db()
    cnx = get_root_conn(config.MASTER_DB)
    cur = cnx.cursor(dictionary=True)
    cur.execute('SELECT db_name FROM tenants JOIN users ON users.tenant_id=tenants.id WHERE users.email=%s', (email,))
    row = cur.fetchone()
    cur.close(); cnx.close()
    return row['db_name'] if row else None
