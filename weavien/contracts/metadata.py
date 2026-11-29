"""Read-only document identity projection. Headings remain body semantics."""
from pathlib import PureWindowsPath
import json
import re
from copy import deepcopy
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DocumentMetadata:
    """Detached JSON properties; YAML remains in Source and is never rewritten."""
    _json: str

    @classmethod
    def from_source(cls, text: str, overrides: dict | None = None):
        return cls(json.dumps(resolve_metadata(text, overrides), ensure_ascii=False, allow_nan=False))

    def to_dict(self) -> dict:
        return json.loads(self._json)

    @property
    def title(self) -> str | None:
        return self.to_dict().get('title') or None


def validate_metadata(values: dict) -> dict:
    if not isinstance(values, dict):
        raise ValueError('metadata must be an object')
    # Metadata is JSON data, never callbacks, Source buffers or renderer state.
    json.dumps(values, allow_nan=False)
    for key in ('title', 'author', 'department', 'date', 'document_type'):
        if key in values and values[key] is not None and not isinstance(values[key], str):
            raise ValueError(f'{key} must be a string or null')
    return deepcopy(values)


def resolve_metadata(text: str, overrides: dict | None = None) -> dict:
    result = validate_metadata(overrides or {})
    lines = text[:16384].lstrip('\ufeff').splitlines()
    if not lines or lines[0].strip() != '---':
        return result
    end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() in {'---', '...'}), None)
    if end is None:
        return result
    for index, line in enumerate(lines[1:end], 1):
        match = re.match(r'^(title|author|department|date|document_type):\s*(.*?)\s*$', line)
        if not match:
            continue
        key, raw = match.groups()
        if key == 'title':
            title = document_identity(text, metadata={})['title']
            if title: result[key] = title
        elif raw.startswith('"'):
            try:
                value = json.loads(raw)
                if isinstance(value, str): result[key] = value
            except ValueError:
                pass
        elif raw.startswith("'") and raw.endswith("'"):
            result[key] = raw[1:-1].replace("''", "'")
        elif raw and not raw.startswith(('[', '{', '|', '>', '&', '*', '!')):
            value = re.split(r'\s+#', raw, maxsplit=1)[0].strip()
            if value not in ('null', '~'): result[key] = value
    return result


def document_identity(text: str, path: str | None = None, metadata: dict | None = None) -> dict:
    metadata = dict(metadata or {})
    yaml_title = ""
    lines = text[:16384].lstrip('\ufeff').splitlines()
    end = None
    if lines and lines[0].strip() == '---':
        end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() in {'---', '...'}), None)
        if end is not None:
            for i in range(1, end):
                match = re.match(r'^title:\s*(.*?)\s*$', lines[i])
                if not match:
                    continue
                value = match[1]
                if value in {'|', '>', '|-', '>-'}:
                    parts = []
                    for line in lines[i + 1:end]:
                        if line and not line[0].isspace():
                            break
                        parts.append(line.strip())
                    yaml_title = ('\n' if value.startswith('|') else ' ').join(parts).strip()
                elif value.startswith('"'):
                    try:
                        yaml_title = json.loads(value)
                    except (ValueError, TypeError):
                        pass
                elif value.startswith("'") and value.endswith("'"):
                    yaml_title = value[1:-1].replace("''", "'")
                else:
                    yaml_title = re.split(r'\s+#', value, maxsplit=1)[0].strip()
                break
    title = str(yaml_title or metadata.get('title') or '').strip()
    body_start = (end + 1) if lines and lines[0].strip() == '---' and end is not None else 0
    # A title candidate is a *plain first body line*, never a Markdown H1/H2/etc.
    # Setext headings (including the === form) also retain their standard
    # Markdown heading meaning. Inferring a candidate must not change Source.
    first_index = next((i for i in range(body_start, len(lines)) if lines[i].strip()), None)
    candidate = lines[first_index].strip() if first_index is not None else ''
    # Filename suggestion is NOT a document title: for a new Markdown file,
    # both `Title` and `# Title` should propose `Title.md`. H1 stays a body
    # heading; this projection never changes Source or Metadata.
    first_line = candidate
    h1 = re.match(r'^#{1}[ \t]+(.+?)\s*$', first_line)
    h1_candidate = (re.sub(r'[ \t]+#+[ \t]*$', '', h1[1]).strip() if h1 else '')
    setext_h1 = bool(first_index is not None and first_index + 1 < len(lines)
                     and re.fullmatch(r'\s*={1,}\s*', lines[first_index + 1]))
    if (len(candidate) > 120
            or re.match(r'^(?:#{1,6}(?:\s|$)|[`~]{3,}|>\s?|\|.*|!\[|\$\$|[-*+]\s+|\d+[.)]\s+)', candidate)
            or re.fullmatch(r'(?:[-*_]\s*){3,}', candidate)
            or (first_index is not None and first_index + 1 < len(lines)
                and re.fullmatch(r'\s*(?:={3,}|-{3,})\s*', lines[first_index + 1]))):
        candidate = ''
    filename_candidate = (h1_candidate if h1 else first_line if setext_h1 else candidate)
    if len(filename_candidate) > 120:
        filename_candidate = ''
    return {'filename': PureWindowsPath(path).name if path else '未命名.md',
            'title': title, 'titleCandidate': candidate,
            'filenameCandidate': filename_candidate,
            'titleOrigin': 'yaml' if yaml_title else 'user' if title else None}


def suggested_filename(text: str, metadata: dict | None = None) -> str:
    identity = document_identity(text, metadata=metadata)
    title = identity['title'] or identity['filenameCandidate'] or '未命名'
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', title).rstrip(' .')[:100] or '未命名'
    if title.upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}:
        title = '_' + title
    return title + '.md'
