import unittest

from service import DocumentService


class Store:
    def fetch(self, document_id):
        return {"id": document_id, "owner_id": "owner-1"}


class DocumentServiceTest(unittest.TestCase):
    def test_owner_can_read(self):
        document = DocumentService(Store()).read(
            {"id": "owner-1", "role": "member"},
            "doc-1",
        )
        self.assertEqual(document["id"], "doc-1")


if __name__ == "__main__":
    unittest.main()
