import unittest

from docshare import documents, memberships, roles
from docshare.app import App
from docshare.errors import Forbidden
from docshare.models import Document, Principal
from docshare.policy import Action
from tests.support import NORTH, NORTH_EDITOR, NORTH_OWNER, NORTH_ROADMAP, OPERATOR, OUTSIDER, SOUTH, seeded_app


class RoleOrderTests(unittest.TestCase):
    def test_higher_roles_include_lower_ones(self) -> None:
        self.assertTrue(roles.allows("owner", "editor"))
        self.assertTrue(roles.allows("editor", "viewer"))
        self.assertFalse(roles.allows("viewer", "editor"))
        self.assertFalse(roles.allows("editor", "owner"))

    def test_only_listed_roles_are_assignable(self) -> None:
        self.assertTrue(roles.is_assignable("viewer"))
        self.assertFalse(roles.is_assignable("suspended"))


class AuthorizeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app: App = seeded_app()

    def test_outsider_is_refused(self) -> None:
        with self.assertRaises(Forbidden):
            self.app.policy.authorize(OUTSIDER, NORTH, Action.READ)

    def test_member_of_one_workspace_is_refused_in_another(self) -> None:
        with self.assertRaises(Forbidden):
            self.app.policy.authorize(NORTH_OWNER, SOUTH, Action.READ)

    def test_operator_reads_without_membership(self) -> None:
        self.app.policy.authorize(OPERATOR, SOUTH, Action.READ)

    def test_operator_cannot_share_delete_or_manage(self) -> None:
        for action in (Action.EDIT, Action.SHARE, Action.DELETE, Action.MANAGE_MEMBERS):
            with self.subTest(action=action), self.assertRaises(Forbidden):
                self.app.policy.authorize(OPERATOR, SOUTH, action)


class MembershipChangeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app: App = seeded_app()

    def test_role_change_applies_to_next_request(self) -> None:
        documents.update_body(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP, "first")
        memberships.change_role(self.app, NORTH_OWNER, NORTH, NORTH_EDITOR.user_id, "viewer")
        with self.assertRaises(Forbidden):
            documents.update_body(self.app, NORTH_EDITOR, NORTH, NORTH_ROADMAP, "second")

    def test_new_member_gets_access_immediately(self) -> None:
        newcomer: Principal = Principal(user_id=40)
        with self.assertRaises(Forbidden):
            documents.get_document(self.app, newcomer, NORTH, NORTH_ROADMAP)
        memberships.add_member(self.app, NORTH_OWNER, NORTH, newcomer.user_id, "viewer")
        document: Document = documents.get_document(self.app, newcomer, NORTH, NORTH_ROADMAP)
        self.assertEqual(document.id, NORTH_ROADMAP)

    def test_unknown_role_cannot_be_assigned(self) -> None:
        with self.assertRaises(ValueError):
            memberships.add_member(self.app, NORTH_OWNER, NORTH, 41, "admin")

    def test_only_owner_manages_members(self) -> None:
        with self.assertRaises(Forbidden):
            memberships.add_member(self.app, NORTH_EDITOR, NORTH, 41, "viewer")


if __name__ == "__main__":
    unittest.main()
