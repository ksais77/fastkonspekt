import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app import auth, storage
from app.main import app


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.data = dict(name="Анна", email="Anna@example.org", password="12345678",
                         password_confirm="12345678")

    def test_guest(self):
        self.assertEqual(self.client.get("/account").url.path, "/login")
        self.assertEqual(self.client.get("/api/summaries").status_code, 401)
        self.assertNotIn("Сохранить изменения", self.client.get("/").text)
        self.data["password_confirm"] = "other"
        self.assertIn("не совпадают", self.client.post("/register", data=self.data).text)

    @patch.object(auth, "get_connection")
    def test_account(self, connection):
        auth.ensure_auth_schema.cache_clear()
        self.addCleanup(auth.ensure_auth_schema.cache_clear)
        cur = connection.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
        row = (7, "Анна", "anna@example.org")
        cur.fetchone.return_value = row
        response = self.client.post("/register", data=self.data)
        self.assertIn("Анна", response.text)
        params = cur.execute.call_args.args[1]
        self.assertEqual(params[1], row[2])
        self.assertTrue(params[2].startswith("$2"))
        with patch.object(storage, "recent", return_value=[dict(title="Урок", id=3)]) as recent:
            self.assertIn("Урок", self.client.get("/account").text)
            recent.assert_called_once_with(7)
        with patch.object(storage, "save", return_value={"id":3}) as save:
            note = dict(title="Урок", content="Текст", length="short", structure="blocks")
            self.assertEqual(self.client.post("/api/summaries", json=note).status_code, 200)
            self.assertEqual(save.call_args.args[0], 7)
        self.assertEqual(self.client.delete("/api/summaries/3", headers={"X-Account":"8"}).status_code, 403)
        self.client.post("/logout")
        self.assertEqual(self.client.get("/api/summaries").status_code, 401)
        cur.fetchone.return_value = None
        self.assertIn("уже зарегистрирована", self.client.post("/register", data=self.data).text)
        cur.fetchone.return_value = (*row, params[2])
        self.assertEqual(self.client.post("/login", data={**self.data, "password":"bad"}).status_code, 401)
        self.assertIn("Анна", self.client.post("/login", data=self.data).text)
