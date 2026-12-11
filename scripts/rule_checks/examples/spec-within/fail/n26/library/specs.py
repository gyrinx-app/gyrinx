class Spec:
    def __init__(self, verb, fields):
        self.verb = verb
        self.fields = fields


class One:
    def __init__(self, within=""):
        self.within = within


class authoring:
    create_thing = None


def specs():
    return [
        Spec(
            authoring.create_thing,
            {"piece": One(within="parts")},
        )
    ]
