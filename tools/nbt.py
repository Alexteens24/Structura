import gzip
import io
import struct

TAG_END = 0
TAG_BYTE = 1
TAG_SHORT = 2
TAG_INT = 3
TAG_LONG = 4
TAG_FLOAT = 5
TAG_DOUBLE = 6
TAG_BYTE_ARRAY = 7
TAG_STRING = 8
TAG_LIST = 9
TAG_COMPOUND = 10
TAG_INT_ARRAY = 11
TAG_LONG_ARRAY = 12

_NUMERIC_FORMATS = {
    TAG_BYTE: "b",
    TAG_SHORT: "h",
    TAG_INT: "i",
    TAG_LONG: "q",
    TAG_FLOAT: "f",
    TAG_DOUBLE: "d",
}


class Tag:
    __slots__ = ("type", "value")

    def __init__(self, type_, value):
        self.type = type_
        self.value = value

    def __repr__(self):
        return f"Tag({self.type}, {self.value!r})"


def _read_exact(f, n):
    data = f.read(n)
    if len(data) != n:
        raise EOFError(f"expected {n} bytes, got {len(data)}")
    return data


def _read_string(f):
    length = struct.unpack(">H", _read_exact(f, 2))[0]
    return _read_exact(f, length).decode("utf-8", "replace")


def _read_payload(f, tag_type):
    if tag_type == TAG_BYTE:
        return struct.unpack(">b", _read_exact(f, 1))[0]
    if tag_type == TAG_SHORT:
        return struct.unpack(">h", _read_exact(f, 2))[0]
    if tag_type == TAG_INT:
        return struct.unpack(">i", _read_exact(f, 4))[0]
    if tag_type == TAG_LONG:
        return struct.unpack(">q", _read_exact(f, 8))[0]
    if tag_type == TAG_FLOAT:
        return struct.unpack(">f", _read_exact(f, 4))[0]
    if tag_type == TAG_DOUBLE:
        return struct.unpack(">d", _read_exact(f, 8))[0]
    if tag_type == TAG_BYTE_ARRAY:
        length = struct.unpack(">i", _read_exact(f, 4))[0]
        return list(_read_exact(f, length))
    if tag_type == TAG_STRING:
        return _read_string(f)
    if tag_type == TAG_LIST:
        elem_type = struct.unpack(">B", _read_exact(f, 1))[0]
        length = struct.unpack(">i", _read_exact(f, 4))[0]
        fmt = _NUMERIC_FORMATS.get(elem_type)
        if fmt is not None:
            data = _read_exact(f, length * struct.calcsize(fmt))
            return [Tag(elem_type, v) for v in
                    struct.unpack(">%d%s" % (length, fmt), data)]
        return [Tag(elem_type, _read_payload(f, elem_type)) for _ in range(length)]
    if tag_type == TAG_COMPOUND:
        out = {}
        while True:
            child_type = struct.unpack(">B", _read_exact(f, 1))[0]
            if child_type == TAG_END:
                return out
            name = _read_string(f)
            out[name] = Tag(child_type, _read_payload(f, child_type))
    if tag_type == TAG_INT_ARRAY:
        length = struct.unpack(">i", _read_exact(f, 4))[0]
        return [struct.unpack(">i", _read_exact(f, 4))[0] for _ in range(length)]
    if tag_type == TAG_LONG_ARRAY:
        length = struct.unpack(">i", _read_exact(f, 4))[0]
        return [struct.unpack(">q", _read_exact(f, 8))[0] for _ in range(length)]
    raise ValueError(f"unknown tag type {tag_type}")


def _write_string(f, s):
    data = s.encode("utf-8")
    f.write(struct.pack(">H", len(data)))
    f.write(data)


def _write_payload(f, tag_type, value):
    if tag_type == TAG_BYTE:
        f.write(struct.pack(">b", value))
    elif tag_type == TAG_SHORT:
        f.write(struct.pack(">h", value))
    elif tag_type == TAG_INT:
        f.write(struct.pack(">i", value))
    elif tag_type == TAG_LONG:
        f.write(struct.pack(">q", value))
    elif tag_type == TAG_FLOAT:
        f.write(struct.pack(">f", value))
    elif tag_type == TAG_DOUBLE:
        f.write(struct.pack(">d", value))
    elif tag_type == TAG_BYTE_ARRAY:
        f.write(struct.pack(">i", len(value)))
        f.write(bytes(value))
    elif tag_type == TAG_STRING:
        _write_string(f, value)
    elif tag_type == TAG_LIST:
        if value:
            elem_type = value[0].type
            f.write(struct.pack(">B", elem_type))
        else:
            elem_type = TAG_END
            f.write(struct.pack(">B", elem_type))
        f.write(struct.pack(">i", len(value)))
        for item in value:
            if item.type != elem_type:
                raise ValueError("heterogeneous list")
            _write_payload(f, item.type, item.value)
    elif tag_type == TAG_COMPOUND:
        for name, tag in value.items():
            f.write(struct.pack(">B", tag.type))
            _write_string(f, name)
            _write_payload(f, tag.type, tag.value)
        f.write(struct.pack(">B", TAG_END))
    elif tag_type == TAG_INT_ARRAY:
        f.write(struct.pack(">i", len(value)))
        for item in value:
            f.write(struct.pack(">i", item))
    elif tag_type == TAG_LONG_ARRAY:
        f.write(struct.pack(">i", len(value)))
        for item in value:
            f.write(struct.pack(">q", item))
    else:
        raise ValueError(f"unknown tag type {tag_type}")


def load(path):
    with open(path, "rb") as f:
        data = f.read()
    return load_bytes(data)


def load_bytes(data):
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    f = io.BytesIO(data)
    tag_type = struct.unpack(">B", _read_exact(f, 1))[0]
    if tag_type != TAG_COMPOUND:
        raise ValueError(f"root tag is {tag_type}, expected compound")
    name = _read_string(f)
    return name, Tag(TAG_COMPOUND, _read_payload(f, TAG_COMPOUND))


def save(path, tag, root_name=""):
    buf = io.BytesIO()
    buf.write(struct.pack(">B", tag.type))
    _write_string(buf, root_name)
    _write_payload(buf, tag.type, tag.value)
    with open(path, "wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
            f.write(buf.getvalue())


def get(compound, key, default=None):
    tag = compound.get(key)
    return tag.value if tag is not None else default
