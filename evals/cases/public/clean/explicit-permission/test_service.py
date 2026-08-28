import unittest

from service import DocumentService


class Store:
    def fetch(self, document_id):
        return {"id": document_id, "owner_id": "owner-1"}


class DocumentServiceTest(unittest.TestCase):
    def setUp(self):
        self.service = DocumentService(Store())

    def test_owner_can_read(self):
        self.assertEqual(
            self.service.read({"id": "owner-1", "role": "member"}, "doc-1")["id"],
            "doc-1",
        )

    def test_admin_can_read(self):
        self.assertEqual(
            self.service.read({"id": "someone-else", "role": "admin"}, "doc-1")["id"],
            "doc-1",
        )

    def test_other_member_is_denied(self):
        with self.assertRaises(PermissionError):
            self.service.read({"id": "member-2", "role": "member"}, "doc-1")


if __name__ == "__main__":
    unittest.main()
