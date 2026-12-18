def setting_group(key, applies_to):
    def decorate(cls):
        return cls

    return decorate


def other(cls):
    return cls


@other
@setting_group("profile-role", "assignment")
class ProfileRole:
    pass


class Plain:
    pass
