
import asyncio
import json
import os
import tempfile
from pathlib import Path

from openhop_core.companion.models import Channel


class PersistentStorage:

    def __init__(self, companion):
        self.companion = companion

        self.directory = (
            Path.home() / ".local/share/wadamesh/backend"
        )

        self.directory.mkdir(
            parents=True, exist_ok=True, mode=0o700
        )

        self.directory.chmod(0o700)

    def save_json(self, filename, data):
        path = self.directory / filename

        content = json.dumps(
            data, indent=2, ensure_ascii=False
        )

        if path.exists():
            if path.read_text() == content:
                return

        fd, tmp = tempfile.mkstemp(dir=self.directory)

        try:
            with os.fdopen(fd, "w") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())

            os.replace(tmp, path)

            dir_fd = os.open(self.directory, os.O_DIRECTORY)

            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)

            print(f"Gespeichert: {filename}")

        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def load_json(self, filename):
        path = self.directory / filename

        if not path.exists():
            return []

        return json.loads(path.read_text())

    def load(self):
        contacts = self.load_json("contacts.json")
        channels = self.load_json("channels.json")

        self.companion.contacts.load_from_dicts(contacts)

        for ch in channels:
            self.companion.channels.set(
                ch["index"],
                Channel(
                    name=ch["name"],
                    secret=bytes.fromhex(ch["secret"])
                )
            )

        print(f"Kontakte geladen: {len(contacts)}")
        print(f"Kanaele geladen: {len(channels)}")

    def save(self):
        contacts = self.companion.contacts.to_dicts()

        channels = []

        for idx in range(
            self.companion.channels.max_channels
        ):
            ch = self.companion.channels.get(idx)

            if ch is not None:
                channels.append({
                    "index": idx,
                    "name": ch.name,
                    "secret": ch.secret.hex()
                })

        self.save_json("contacts.json", contacts)
        self.save_json("channels.json", channels)

    async def autosave(self):
        while True:
            self.save()
            await asyncio.sleep(5)
