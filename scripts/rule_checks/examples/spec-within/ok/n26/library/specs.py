class Spec:
    def __init__(self, verb, fields):
        self.verb = verb
        self.fields = fields


class One:
    def __init__(self, within=""):
        self.within = within


class Text:
    pass


class authoring:
    add_part = None
    create_slot = None
    create_thing = None
    add_plain = None


def specs():
    return [
        Spec(
            authoring.add_part,
            {"piece": One(within="parts")},
        ),
        Spec(
            authoring.create_slot,
            {"picklist": One(within="picklists")},
        ),
        Spec(
            authoring.create_thing,
            {"name": Text()},
        ),
        Spec(
            authoring.add_plain,
            {"piece": One(within="")},
        ),
    ]
