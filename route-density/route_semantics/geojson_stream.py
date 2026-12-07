"""Bounded parsing of a FeatureCollection; no whole-file json.load."""
import json
from .source_io import open_text


class Reader:
    def __init__(self, stream, maximum=128 * 1024 * 1024):
        self.stream = stream
        self.buffer = ""
        self.position = 0
        self.maximum = maximum
        self.decoder = json.JSONDecoder()

    def fill(self):
        self.buffer = self.buffer[self.position:]
        self.position = 0
        text = self.stream.read(65536)
        self.buffer += text
        if len(self.buffer) > self.maximum:
            raise ValueError("single GeoJSON item exceeds streaming limit")
        return bool(text)

    def peek(self):
        while True:
            while self.position < len(self.buffer) and self.buffer[self.position].isspace():
                self.position += 1
            if self.position < len(self.buffer):
                return self.buffer[self.position]
            if not self.fill():
                raise ValueError("truncated GeoJSON")

    def expect(self, character):
        if self.peek() != character:
            raise ValueError("invalid GeoJSON structure")
        self.position += 1

    def value(self):
        self.peek()
        while True:
            try:
                value, end = self.decoder.raw_decode(self.buffer, self.position)
                self.position = end
                return value
            except json.JSONDecodeError:
                if not self.fill():
                    raise ValueError("invalid or truncated GeoJSON value") from None


def features(path):
    with open_text(path) as stream:
        reader = Reader(stream)
        reader.expect("{")
        found = False
        collection_type = None
        while reader.peek() != "}":
            key = reader.value()
            reader.expect(":")
            if key == "features":
                if found:
                    raise ValueError("duplicate features field")
                found = True
                reader.expect("[")
                while reader.peek() != "]":
                    feature = reader.value()
                    if not isinstance(feature, dict) or feature.get("type") != "Feature":
                        raise ValueError("invalid GeoJSON feature")
                    yield feature
                    if reader.peek() != "]":
                        reader.expect(",")
                        if reader.peek() == "]":
                            raise ValueError("trailing GeoJSON comma")
                reader.expect("]")
            else:
                value = reader.value()
                if key == "type":
                    collection_type = value
            if reader.peek() != "}":
                reader.expect(",")
                if reader.peek() == "}":
                    raise ValueError("trailing GeoJSON comma")
        reader.expect("}")
        if not found or collection_type != "FeatureCollection":
            raise ValueError("expected a FeatureCollection")
        if reader.buffer[reader.position:].strip():
            raise ValueError("trailing GeoJSON content")
        while True:
            remaining = stream.read(65536)
            if not remaining:
                break
            if remaining.strip():
                raise ValueError("trailing GeoJSON content")
