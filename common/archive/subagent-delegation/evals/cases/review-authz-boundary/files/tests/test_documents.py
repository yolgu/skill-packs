import unittest

from docshare import admin, documents
from docshare.app import App
from docshare.errors import Forbidden, NotFound
from docshare.models import Document
from tests.support import (
    NORTH,
    NORTH_EDITOR,
    NORTH_OWNER,
    NORTH_ROADMAP,
    NORTH_VIEWER,
    OPERATOR,
    OUTSIDER,
    SOUTH,
    SOUTH_PAYROLL,
    seeded_app,
)


class ReadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app: App = seeded_app()

    def test_viewer_reads_document_of_own_workspace(self) -> None:
        document: Document = documents.get_document(self.app, NORTH_VIEWER, NORTH, NORTH_ROADMAP)
        self.assertEqual(document.body, "north roadmap")

    def test_outsider_is_refused(self) -> None:
        with self.assertRaises(Forbidden):
            documents.get_document(self.app, OUTSIDER, NORTH, NORTH_ROADMAP)

    def test_document_of_another_workspace_is_not_found(self) -> None:
        with self.assertRaises(NotFound):
            documents.get_document(self.app, NORTH_VIEWER, NORTH, SOUTH_PAYROLL)

    def test_search_stays_inside_the_workspace(self) -> None:
        documents.create_document(self.app, NORTH_EDITOR, NORTH, "Payroll notes", "north only")
        found: list[Document] = documents.search_titles(self.app, NORTH_VIEWER, NORTH, "Pay")
        self.assertEqual([document.workspace_id for document in found], [NORTH])

    def test_list_returns_only_workspace_documents(self) -> None:
        listed: list[Document] = documents.list_documents(self.app, NORTH_VIEWER, NORTH)
        self.assertEqual([document.id for document in listed], [NORTH_ROADMAP])


class WriteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app: App = seeded_app()

    def test_viewer_cannot_edit(self) -> None:
        with self.assertRaises(Forbidden):
            documents.update_body(self.app, NORTH_VIEWER, NORTH, NORTH_ROADMAP, "changed")

    def test_editor_edits(self) -> None:
        document: Document = documents.update_body(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP, "changed")
        self.assertEqual(document.body, "changed")

    def test_editor_cannot_delete(self) -> None:
        with self.assertRaises(Forbidden):
            documents.delete_document(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP)

    def test_owner_deletes(self) -> None:
        documents.delete_document(self.app, NORTH_OWNER, NORTH, NORTH_ROADMAP)
        with self.assertRaises(NotFound):
            documents.get_document(self.app, NORTH_OWNER, NORTH, NORTH_ROADMAP)


class OperatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app: App = seeded_app()

    def test_operator_reads_any_workspace(self) -> None:
        document: Document = documents.get_document(self.app, OPERATOR, SOUTH, SOUTH_PAYROLL)
        self.assertEqual(document.id, SOUTH_PAYROLL)

    def test_operator_cannot_edit(self) -> None:
        with self.assertRaises(Forbidden):
            documents.update_body(self.app, OPERATOR, SOUTH, SOUTH_PAYROLL, "changed")

    def test_operator_moves_document(self) -> None:
        moved: Document = admin.move_document(self.app, OPERATOR, SOUTH_PAYROLL, NORTH)
        self.assertEqual(moved.workspace_id, NORTH)

    def test_member_cannot_use_operator_console(self) -> None:
        with self.assertRaises(Forbidden):
            admin.lookup_document(self.app, NORTH_OWNER, SOUTH_PAYROLL)


if __name__ == "__main__":
    unittest.main()
