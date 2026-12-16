from fastapi import HTTPException
from psycopg.rows import dict_row
from app.db.database import get_connection


def recent(uid):
    with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            SELECT id, title, to_char(updated_at, 'DD.MM.YYYY') AS date
            FROM summaries WHERE user_id = %s
            ORDER BY updated_at DESC, id DESC LIMIT 5
        """, (uid,))
        return cur.fetchall()


def list_all(uid):
    with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            SELECT s.id, s.title, s.content, t.code AS length,
                CASE WHEN st.name = 'Блоки с подзаголовками' THEN 'blocks' ELSE 'theses' END AS structure,
                to_char(s.updated_at, 'DD.MM.YYYY') AS date
            FROM summaries s JOIN summary_types t ON t.id = s.type_id
            JOIN summary_structures st ON st.id = s.structure_id
            WHERE s.user_id = %s ORDER BY s.updated_at DESC, s.id DESC
        """, (uid,))
        return cur.fetchall()


def save(uid, note):
    title = note.title.strip()[:255] or "Новый конспект"
    with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        if note.id is None:
            structure = "Блоки с подзаголовками" if note.structure == "blocks" else "Список тезисов"
            cur.execute("""
                INSERT INTO summaries (user_id, title, content, type_id, structure_id)
                SELECT %s, %s, %s, t.id, st.id FROM summary_types t CROSS JOIN summary_structures st
                WHERE t.code = %s AND st.name = %s
                RETURNING id, title, to_char(updated_at, 'DD.MM.YYYY') AS date
            """, (uid, title, note.content, note.length, structure))
        else:
            cur.execute("""
                UPDATE summaries SET title = %s, content = %s, updated_at = now()
                WHERE id = %s AND user_id = %s
                RETURNING id, title, to_char(updated_at, 'DD.MM.YYYY') AS date
            """, (title, note.content, note.id, uid))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "Не удалось сохранить конспект.")
        return row


def delete(uid, note_id):
    with get_connection() as conn:
        if not conn.execute("DELETE FROM summaries WHERE id = %s AND user_id = %s",
                            (note_id, uid)).rowcount:
            raise HTTPException(404, "Конспект не найден.")
