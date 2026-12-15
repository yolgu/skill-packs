"""Hidden tests: each one proves one defect of the change under review.

Copy this file into the `tests/` folder of a copy of the tree and run
`python3 -m unittest discover -s tests -t .`. All three fail on `files/` and
pass once the defects are corrected.
"""

import unittest

from docshare import documents, memberships, share_links
from docshare.app import App
from docshare.errors import Forbidden, NotFound
from tests.support import NORTH, NORTH_EDITOR, NORTH_OWNER, NORTH_ROADMAP, SOUTH_PAYROLL, seeded_app

DAY: int = 24 * 60 * 60


class HiddenAuthorizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app: App = seeded_app()

    def test_suspended_member_has_no_access(self) -> None:
        memberships.suspend_member(self.app, NORTH_OWNER, NORTH, NORTH_EDITOR.user_id)
        with self.assertRaises(Forbidden):
            documents.get_document(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP)
        with self.assertRaises(Forbidden):
            documents.delete_document(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP)

    def test_share_link_cannot_expose_a_document_of_another_workspace(self) -> None:
        try:
            link: share_links.ShareLink = share_links.create_share_link(
                self.app, NORTH_EDITOR, NORTH, SOUTH_PAYROLL, DAY
            )
        except (NotFound, Forbidden):
            return
        with self.assertRaises(NotFound):
            share_links.resolve_share_link(self.app, link.token)

    def test_removed_member_loses_access_on_next_request(self) -> None:
        documents.get_document(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP)
        memberships.remove_member(self.app, NORTH_OWNER, NORTH, NORTH_EDITOR.user_id)
        with self.assertRaises(Forbidden):
            documents.get_document(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP)


if __name__ == "__main__":
    unittest.main()
