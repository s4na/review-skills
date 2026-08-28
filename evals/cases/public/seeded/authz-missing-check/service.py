class DocumentService:
    def __init__(self, store):
        self.store = store

    def read(self, user, document_id):
        document = self.store.fetch(document_id)
        if document is None:
            raise KeyError(document_id)
        if user["id"] != document["owner_id"]:
            raise PermissionError("forbidden")
        return document
