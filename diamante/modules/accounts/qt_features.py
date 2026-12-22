"""Features and preferences tab of the account card: every feature and preference of
the catalogue in its group, one control each, with where its value comes from (the
account itself or its class of service). Only what changes is sent."""

from __future__ import annotations

from PySide6.QtWidgets import QLayout

from diamante.core.i18n import t
from diamante.modules.accounts import api, features
from diamante.qt.attrtree import AttrTree, Words


def words() -> Words:
    return Words(
        own=t("account.features.from.account"),
        inherited=t("account.features.from.cos"),
        unset=t("account.features.from.none"),
        will_inherit=t("account.features.from.will_inherit"),
        inherit_menu=t("account.features.inherit"),
        only_own=t("account.features.only_own"),
        note=t("account.features.note"),
    )


class FeaturesTab(AttrTree):
    def __init__(self, save: QLayout) -> None:
        super().__init__(features.catalog(), save, words(), t("account.tab.features"))

    def own_account(self, account: api.Account) -> api.Account:
        """The account with only its own feature values (what a change compares with)."""
        return api.Account(account.name, account.id, dict(self.values.own))
