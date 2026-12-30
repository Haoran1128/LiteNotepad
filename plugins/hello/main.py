def activate(api):
    def upper_selection():
        sel = api.get_selection()
        if sel:
            api.replace_selection(sel.upper())

    api.register_command(
        "say_hello",
        "Say Hello",
        lambda: api.show_info("Hello", "Hello from LiteNotepad plugin!"),
        shortcut="Ctrl+Alt+H",
    )

def deactivate(api):
    pass