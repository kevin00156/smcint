"""`(name, value)` pairs in an order that is somebody else's.

An entity's attributes and a variable line's cells are both written by the
IDE in an order of its own, and both hold names smcint has no use for. So a
change to one of them leaves every other pair where it stood, and a pair
that was not there is put where the IDE would have written it.
"""


def placed(pairs, name, value, order):
    """The pairs with `name` set to `value`, or without it for None.

    `order` is where the IDE writes each name it is known to write. A new
    pair goes before the first pair that the order has after it; a pair
    the order does not list has new ones put before it.
    """
    rest = [pair for pair in pairs if pair[0] != name]
    if value is None:
        return rest
    if len(rest) < len(pairs):
        return [(name, value) if pair[0] == name else pair for pair in pairs]
    later = order[order.index(name) + 1:] if name in order else ()
    known = set(order)
    place = next((number for number, pair in enumerate(rest)
                  if pair[0] in later or pair[0] not in known), len(rest))
    return rest[:place] + [(name, value)] + rest[place:]
