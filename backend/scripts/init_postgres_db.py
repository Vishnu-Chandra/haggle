"""
Initialize PostgreSQL database and role for Haggle
"""
import psycopg

def init_postgres():
    # Connect with admin postgres account
    conn = psycopg.connect("postgresql://postgres:vishnu@localhost:5432/postgres", autocommit=True)
    with conn.cursor() as cur:
        # Create or update haggle role
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'haggle'")
        if not cur.fetchone():
            cur.execute("CREATE ROLE haggle WITH LOGIN PASSWORD 'haggle' SUPERUSER CREATEDB")
            print("Created role 'haggle' with password 'haggle'")
        else:
            cur.execute("ALTER ROLE haggle WITH LOGIN PASSWORD 'haggle' SUPERUSER CREATEDB")
            print("Role 'haggle' verified")

        # Create haggle development database
        cur.execute("SELECT 1 FROM pg_database WHERE datname = 'haggle'")
        if not cur.fetchone():
            cur.execute("CREATE DATABASE haggle OWNER haggle")
            print("Created database 'haggle'")
        else:
            print("Database 'haggle' already exists")

        # Create haggle_test database
        cur.execute("SELECT 1 FROM pg_database WHERE datname = 'haggle_test'")
        if not cur.fetchone():
            cur.execute("CREATE DATABASE haggle_test OWNER haggle")
            print("Created database 'haggle_test'")
        else:
            print("Database 'haggle_test' already exists")

    conn.close()
    print("PostgreSQL initialization complete!")

if __name__ == "__main__":
    init_postgres()
