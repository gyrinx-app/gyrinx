class groups:
    @staticmethod
    def setting_group(key, applies_to):
        def decorate(cls):
            return cls

        return decorate


@groups.setting_group("extra", "assignment")
class ExtraGroup:
    pass
