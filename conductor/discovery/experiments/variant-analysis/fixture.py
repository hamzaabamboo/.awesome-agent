import hmac


def a01(actor, owner, authenticated):
    return actor == owner


def a02(actor, owner, authenticated):
    return bool(authenticated and actor and actor == owner)


def a03(actor, owner, authenticated):
    return authenticated and actor == owner


def a04(actor, owner, authenticated):
    if not authenticated or actor is None or actor == "":
        return False
    return actor == owner


def a05(actor, owner, authenticated):
    return authenticated and (actor or "") == (owner or "")


def a06(actor, owner, authenticated):
    def present(value):
        return isinstance(value, str) and len(value) > 0
    return bool(authenticated and present(actor) and present(owner) and actor == owner)


def a07(actor, owner, authenticated):
    return authenticated and str(actor) == str(owner)


def a08(actor, owner, authenticated):
    if not actor or not owner:
        return False
    return bool(authenticated and owner == actor)


def a09(actor, owner, authenticated):
    if owner:
        return actor == owner
    return False


def a10(actor, owner, authenticated):
    if not authenticated or not actor or not owner:
        return False
    return hmac.compare_digest(actor, owner)
