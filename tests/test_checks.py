"""Автотесты проверок файла, текста, защиты и сверки.

Запуск из папки проекта:  python -m unittest tests.test_checks -v
Модель и сервер не нужны.
"""
import io
import unittest
import zipfile

import docx

from app import extract, security, verify
from app.limits import MAX_FILE_BYTES, MAX_TEXT_CHARS

TEXT = "Фотосинтез это процесс образования органических веществ из углекислого газа и воды на свету. " * 5


def make_docx(text: str = TEXT) -> bytes:
    d = docx.Document()
    d.add_paragraph(text)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def fails(test, filename, data, part):
    with test.assertRaises(extract.ExtractError) as ctx:
        extract.extract_text(filename, data)
    test.assertIn(part, str(ctx.exception))


class FileChecks(unittest.TestCase):
    def test_good_files(self):
        self.assertIn("Фотосинтез", extract.extract_text("a.txt", TEXT.encode()))
        self.assertIn("Фотосинтез", extract.extract_text("a.docx", make_docx()))

    def test_empty(self):
        fails(self, "a.txt", b"", "пустой")

    def test_too_big(self):
        fails(self, "a.txt", b"a " * MAX_FILE_BYTES, "слишком большой")

    def test_renamed_exe_as_pdf(self):
        fails(self, "a.pdf", b"MZ\x90\x00" + b"\x00" * 100, "не похож на PDF")

    def test_renamed_pdf_as_docx(self):
        fails(self, "a.docx", b"%PDF-1.4 ...", "не похож на DOCX")

    def test_zip_without_word(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("hello.txt", "hi")
        fails(self, "a.docx", buf.getvalue(), "нет документа Word")

    def test_old_doc(self):
        fails(self, "a.docx", b"\xd0\xcf\x11\xe0" + b"\x00" * 50, ".doc")

    def test_binary_as_txt(self):
        fails(self, "a.txt", b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4, "не похож на текстовый")

    def test_utf16_txt_is_fine(self):
        self.assertIn("Фотосинтез", extract.extract_text("a.txt", TEXT.encode("utf-16")))

    def test_unknown_extension(self):
        fails(self, "a.exe", b"abc", "Неподдерживаемый")


class TextChecks(unittest.TestCase):
    def test_too_short(self):
        fails(self, "a.txt", "Два слова".encode(), "слишком мало")

    def test_too_long(self):
        fails(self, "a.txt", ("слово " * (MAX_TEXT_CHARS // 5)).encode(), "слишком большой")

    def test_broken_encoding(self):
        fails(self, "a.txt", ("\ufffd\ufffd\ufffd слово " * 30).encode(), "не читается")

    def test_only_symbols(self):
        fails(self, "a.txt", ("1234 5678 ## " * 30).encode(), "не читается")

    def test_prepare_text(self):
        self.assertTrue(extract.prepare_text("  " + TEXT + "\r\n"))
        with self.assertRaises(extract.ExtractError):
            extract.prepare_text("   ")
        with self.assertRaises(extract.ExtractError):
            extract.prepare_text("мало")


class Security(unittest.TestCase):
    def test_safe_filename(self):
        f = security.safe_filename
        self.assertEqual(f("../../etc/passwd"), "passwd")
        self.assertEqual(f("C:\\Users\\k\\отчёт.docx"), "отчёт.docx")
        self.assertEqual(f('<script>alert(1)</script>.txt'), "script.txt")  # слэш режет путь, теги не остаются
        self.assertNotIn("<", f('a<b>c.txt'))
        self.assertEqual(f(None), "document")
        self.assertEqual(f("..."), "document")
        long = f("а" * 500 + ".pdf")
        self.assertLessEqual(len(long), 100)
        self.assertTrue(long.endswith(".pdf"))


class Verify(unittest.TestCase):
    ORIGINAL = (
        "Фотосинтез происходит в хлоропластах. Световая фаза идёт на мембранах тилакоидов. "
        "В темновой фазе углекислый газ превращается в глюкозу. Всего образуется 6 молекул кислорода."
    )

    def test_good_summary(self):
        c = verify.check_summary(self.ORIGINAL, "- Фотосинтез происходит в хлоропластах.\n- Образуется 6 молекул кислорода.")
        self.assertEqual(c["unsupported_numbers"], [])
        self.assertEqual(c["unsupported_sentences"], [])

    def test_invented_number_and_sentence(self):
        c = verify.check_summary(
            self.ORIGINAL,
            "- Фотосинтез открыл Ломоносов в 1748 году благодаря экспериментам с растениями.",
        )
        self.assertEqual(c["unsupported_numbers"], ["1748"])
        self.assertEqual(len(c["unsupported_sentences"]), 1)
        self.assertEqual(verify.verdict(c), "ПРОВЕРИТЬ ГЛАЗАМИ")

    def test_headings_ignored(self):
        c = verify.check_summary(self.ORIGINAL, "## Совсем другое название\n- Фотосинтез происходит в хлоропластах.")
        self.assertEqual(c["unsupported_sentences"], [])


if __name__ == "__main__":
    unittest.main()
