from app.db.database import get_connection


def save(filename: str, summary: str) -> dict:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO documents (original_filename, file_format, extracted_text, user_id)
                VALUES (%s, %s, %s, %s)
                RETURNING id, original_filename, created_at
                """,
                (filename, None, None, None),
            )
            document = cur.fetchone()

            cur.execute(
                """
                INSERT INTO summaries (user_id, document_id, type_id, structure_id, title, content)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, created_at
                """,
                (None, document[0], 1, 1, filename, summary),
            )
            result = cur.fetchone()

        conn.commit()

    return {
        "id": result[0],
        "filename": document[1],
        "summary": summary,
        "created_at": result[1].strftime("%d.%m.%Y %H:%M"),
    }


def list_all() -> list[dict]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT s.id, d.original_filename, s.content, s.created_at
                FROM summaries s
                JOIN documents d ON d.id = s.document_id
                ORDER BY s.created_at DESC
                """
            )
            rows = cur.fetchall()

    return [
        {
            "id": row[0],
            "filename": row[1],
            "summary": row[2],
            "created_at": row[3].strftime("%d.%m.%Y %H:%M"),
        }
        for row in rows
    ]