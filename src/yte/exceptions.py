class YteError(Exception):
    def __init__(self, msg, context):
        super().__init__(msg)
        if isinstance(msg, Exception):
            msg = f"{msg.__class__.__name__}: {msg}"
        section = (
            "in section /" + "/".join(context.template) if context else "at top level"
        )
        self.msg = f"Error processing template {section}: {msg}"
        super().__init__(self.msg)
