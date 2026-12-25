"""What the title of the IDE's main window says.

With a project open it reads `<project> - <device> - Sysmac Studio (64bit)`;
on the start page there is nothing in front of the product's name. The name
is the same in every display language, being the product's.
"""

PRODUCT = "Sysmac Studio"
_JOINT = " - "


def project_of(title):
    """The project a main window has open, or None on the start page.

    The device's name is the last thing before the product's, so the
    project is everything before that. A device whose own name holds the
    joint would be read into the project's; such a title then matches no
    request, which is the safe way to be wrong.
    """
    head, found, _tail = title.rpartition(PRODUCT)
    if not found or not head.endswith(_JOINT):
        return None
    project, joint, _device = head[:-len(_JOINT)].rpartition(_JOINT)
    return project if joint and project else None
