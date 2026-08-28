class DocumentService:
    def __init__(self, store):
        self.store = store

    def read(self, user, document_id):
        document = self.store.fetch(document_id)
        if document is None:
            raise KeyError(document_id)
        is_owner = user["id"] == document["owner_id"]
        is_admin = user["role"] == "admin"
        if not is_owner and not is_admin:
            raise PermissionError("forbidden")
        return document
