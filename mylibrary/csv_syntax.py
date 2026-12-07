"""Строгий CSV-синтаксис, независимый от проверки полей и хранилища."""

from dataclasses import dataclass
from .validation import WHITE_SPACE


@dataclass(frozen=True)
class Record:
    start_line: int
    fields: list[str]
    blank: bool
    end_offset: int


class CsvSyntaxError(ValueError):
    def __init__(self, detection_line, record_start, reason):
        self.detection_line = detection_line
        self.record_start = record_start
        self.reason = reason
        super().__init__(f"Строка {detection_line}, начало записи {record_start}: {reason}")


def records(text, checkpoint=None):
    offset = record_offset = 0
    line = start_line = 1
    fields, value = [], []
    state = "start"
    next_checkpoint = 0
    while offset < len(text):
        if checkpoint is not None and offset >= next_checkpoint:
            checkpoint(offset)
            next_checkpoint = offset + 4096
        character = text[offset]
        if state == "quoted":
            if character == '"':
                state = "closed"
                offset += 1
                continue
            if character == "\r" and text[offset:offset + 2] == "\r\n":
                value.append("\r\n")
                offset += 2
                line += 1
                continue
            if character in "\r\n":
                line += 1
            value.append(character)
            offset += 1
            continue
        if state == "closed" and character == '"':
            value.append('"')
            state = "quoted"
        elif character == '"':
            if state != "start":
                raise CsvSyntaxError(line, start_line, "Кавычка допустима только в начале поля")
            state = "quoted"
        elif character == ";":
            fields.append("".join(value))
            value = []
            state = "start"
        elif character in "\r\n":
            if character == "\r" and text[offset:offset + 2] != "\r\n":
                raise CsvSyntaxError(line, start_line, "Одиночный CR вне кавычек запрещён")
            end = offset + (2 if character == "\r" else 1)
            fields.append("".join(value))
            yield Record(start_line, fields, not text[record_offset:offset].strip(WHITE_SPACE), end)
            offset = record_offset = end
            line += 1
            start_line = line
            fields, value = [], []
            state = "start"
            continue
        elif state == "closed":
            raise CsvSyntaxError(line, start_line, "Лишние символы после закрывающей кавычки")
        else:
            value.append(character)
            state = "plain"
        offset += 1
    if checkpoint is not None:
        checkpoint(len(text))
    if state == "quoted":
        raise CsvSyntaxError(line, start_line, "Незакрытое поле в кавычках")
    if record_offset < len(text):
        fields.append("".join(value))
        yield Record(start_line, fields, not text[record_offset:].strip(WHITE_SPACE), len(text))
