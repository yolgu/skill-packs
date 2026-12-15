import unittest

from docshare import admin, documents, share_links
from docshare.app import App
from docshare.errors import Forbidden, NotFound
from docshare.models import Document
from docshare.share_links import MAX_LIFETIME_SECONDS, ShareLink
from tests.support import (
    NORTH,
    NORTH_EDITOR,
    NORTH_OWNER,
    NORTH_ROADMAP,
    NORTH_VIEWER,
    OPERATOR,
    SOUTH,
    SOUTH_OWNER,
    ManualClock,
    seeded_app,
)

DAY: int = 24 * 60 * 60


class ShareLinkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock: ManualClock = ManualClock()
        self.app: App = seeded_app(self.clock)

    def test_editor_shares_and_anyone_with_the_token_reads(self) -> None:
        link: ShareLink = share_links.create_share_link(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP, DAY)
        document: Document = share_links.resolve_share_link(self.app, link.token)
        self.assertEqual(document.body, "north roadmap")
        self.assertEqual(link.workspace_id, NORTH)

    def test_viewer_cannot_share(self) -> None:
        with self.assertRaises(Forbidden):
            share_links.create_share_link(self.app, NORTH_VIEWER, NORTH, NORTH_ROADMAP, DAY)

    def test_operator_cannot_share(self) -> None:
        with self.assertRaises(Forbidden):
            share_links.create_share_link(self.app, OPERATOR, NORTH, NORTH_ROADMAP, DAY)

    def test_lifetime_is_bounded(self) -> None:
        with self.assertRaises(ValueError):
            share_links.create_share_link(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP, MAX_LIFETIME_SECONDS + 1)

    def test_link_expires(self) -> None:
        link: ShareLink = share_links.create_share_link(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP, DAY)
        self.clock.advance(DAY)
        with self.assertRaises(NotFound):
            share_links.resolve_share_link(self.app, link.token)

    def test_revoked_link_stops_working(self) -> None:
        link: ShareLink = share_links.create_share_link(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP, DAY)
        share_links.revoke_share_link(self.app, NORTH_OWNER, NORTH, link.token)
        with self.assertRaises(NotFound):
            share_links.resolve_share_link(self.app, link.token)

    def test_other_workspace_cannot_revoke(self) -> None:
        link: ShareLink = share_links.create_share_link(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP, DAY)
        with self.assertRaises(NotFound):
            share_links.revoke_share_link(self.app, SOUTH_OWNER, SOUTH, link.token)

    def test_link_stops_working_when_document_moves_to_another_workspace(self) -> None:
        link: ShareLink = share_links.create_share_link(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP, DAY)
        admin.move_document(self.app, OPERATOR, NORTH_ROADMAP, SOUTH)
        with self.assertRaises(NotFound):
            share_links.resolve_share_link(self.app, link.token)

    def test_link_works_again_when_document_moves_back(self) -> None:
        link: ShareLink = share_links.create_share_link(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP, DAY)
        admin.move_document(self.app, OPERATOR, NORTH_ROADMAP, SOUTH)
        admin.move_document(self.app, OPERATOR, NORTH_ROADMAP, NORTH)
        self.assertEqual(share_links.resolve_share_link(self.app, link.token).id, NORTH_ROADMAP)

    def test_deleting_the_document_removes_its_links(self) -> None:
        link: ShareLink = share_links.create_share_link(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP, DAY)
        documents.delete_document(self.app, NORTH_OWNER, NORTH, NORTH_ROADMAP)
        with self.assertRaises(NotFound):
            share_links.resolve_share_link(self.app, link.token)


if __name__ == "__main__":
    unittest.main()
