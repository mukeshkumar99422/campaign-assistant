def render(template: str, name: str, single_line: bool = False) -> str:
    """Plain string replacement: participant data never goes through a template engine."""
    out = template.replace("{{name}}", name.strip())
    return " ".join(out.split()) if single_line else out
