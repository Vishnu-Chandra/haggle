import psycopg

def check():
    conn = psycopg.connect('postgresql://haggle:haggle@localhost:5432/haggle')
    with conn.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name")
        tables = [r[0] for r in cur.fetchall()]
        print(f"PostgreSQL Tables in 'haggle' (Total: {len(tables)}):")
        for t in tables:
            print("  -", t)
    conn.close()

if __name__ == "__main__":
    check()
