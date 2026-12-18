def setting_group(key, applies_to):
    def decorate(cls):
        return cls

    return decorate


@setting_group("profile-role", "assignment")
class ProfileRole:
    pass


@setting_group("left-out", "assignment")
class LeftOut:
    pass
