"""Helpers for the tests of the Allowed now tree (approvals_sections.AllowedSection): its entries, not its groups."""
from sandbox_ai_app import approvals_sections as sections


def count(allowed):
    """How many entries the section lists (a name once, its addresses folded under it; groups not counted)."""
    return sum(sections.leaf_count(group["rows"]) for group in allowed.groups)


def item_of(allowed, destination, group=None):
    """The tree item of the row (or group) whose destination is DESTINATION (in the group of that title, if given)."""
    for node in allowed.nodes:
        parent = node["item"].parent()
        if node["destination"] == destination and (group is None or (parent is not None and
                                                                       parent.text(0).startswith(group))):
            return node["item"]
    raise LookupError(destination)


def select(allowed, *destinations):
    """Select the rows of DESTINATIONS (only them)."""
    allowed.tree.clearSelection()
    for destination in destinations:
        item_of(allowed, destination).setSelected(True)


def entries(allowed):
    """[[five cells]] of the rows (not the groups, not the addresses under a name), in tree order."""
    return [[node["item"].text(c) for c in range(5)] for node in allowed.nodes
            if not (node.get("group") or node.get("child") or node.get("container"))]


def groups(allowed):
    """The texts of the group headers shown, in order."""
    return [node["item"].text(0) for node in allowed.nodes if node.get("group") and not node["item"].isHidden()]


def visible(allowed):
    """The destinations of every item shown (a folded name's addresses are shown only when it is unfolded)."""
    found = []

    def walk(item):
        for index in range(item.childCount()):
            child = item.child(index)
            if not child.isHidden():
                found.append(child.text(0))
                if child.isExpanded():
                    walk(child)
    walk(allowed.tree.invisibleRootItem())
    return found
