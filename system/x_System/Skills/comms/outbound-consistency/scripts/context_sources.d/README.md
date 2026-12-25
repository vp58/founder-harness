# Context source plugins

Drop one Python file per new integration here. It must define:

    SOURCE = {"id": "whatsapp", "label": "WhatsApp", "core": False, "search": fn}

where fn(terms, person, domains) returns evidence lines and raises on any access failure.
The sweep in ../context_sources.py loads every file here on each run and replaces a stub with the same id.
