import os
import psycopg

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://fastkonspekt:fastkonspekt@localhost:5433/fastkonspekt"
)


def get_connection():
    return psycopg.connect(DATABASE_URL, connect_timeout=4)

if __name__ == "__main__":
    try:
        with get_connection() as conn:
            conn.execute("SET TRANSACTION READ ONLY")
            conn.execute("""
                SELECT u.id, u.email, u.password_hash, s.id, s.user_id, s.title, s.content,
                       s.updated_at, t.code, st.name
                FROM users u, summaries s, summary_types t, summary_structures st
                WHERE s.type_id = t.id AND s.structure_id = st.id LIMIT 0
            """)
            print("Подключение установлено. База:", conn.execute("SELECT current_database()").fetchone()[0])
    except psycopg.Error as error:
        raise SystemExit(f"Ошибка проверки PostgreSQL: {error}")
