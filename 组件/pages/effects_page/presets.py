"""Persistent source selections, separate from the game's runtime state."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile
import uuid


class PresetError(ValueError):
    pass


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    sources: tuple[str, ...]


def default_preset_path():
    return Path(os.environ['LOCALAPPDATA']) / 'DeskrawlEffectsTool' / 'presets.json'


def clean_name(name):
    if not isinstance(name, str):
        raise PresetError('预设名称必须是文字。')
    name = name.strip()
    if not name or len(name) > 32 or not name.isprintable():
        raise PresetError('预设名称须为 1 至 32 个可见字符。')
    return name


def clean_sources(sources):
    if not isinstance(sources, (list, tuple)) or not sources or any(
        not isinstance(item, str) or not item.strip() for item in sources
    ):
        raise PresetError('请先加入至少一个叠加来源。')
    return tuple(sorted(set(sources)))


class PresetStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else default_preset_path()
        self._items = []
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(data, dict) or not isinstance(data.get('presets'), list):
                raise PresetError('预设文件结构不正确。')
            ids, names = set(), set()
            for item in data['presets']:
                if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not item['id']:
                    raise PresetError('预设标识不正确。')
                preset = Preset(item['id'], clean_name(item.get('name')), clean_sources(item.get('sources')))
                if preset.id in ids or preset.name.casefold() in names:
                    raise PresetError('预设文件存在重复名称或标识。')
                ids.add(preset.id);names.add(preset.name.casefold())
                self._items.append(preset)
        except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
            raise PresetError(f'预设读取失败，原文件已保留：{self.path}\n{exc}') from exc

    def all(self):
        return sorted(self._items, key=lambda item: item.name.casefold())

    def get(self, preset_id):
        preset = next((item for item in self._items if item.id == preset_id), None)
        if preset is None:
            raise PresetError('该预设不存在，请重新选择。')
        return preset

    def save(self, name, sources, preset_id=None):
        name = clean_name(name)
        sources = clean_sources(sources)
        if preset_id is not None:
            self.get(preset_id)
        if any(item.name.casefold() == name.casefold() and item.id != preset_id for item in self._items):
            raise PresetError('已有同名预设，请使用其他名称。')
        preset = Preset(preset_id or uuid.uuid4().hex, name, sources)
        items = [item for item in self._items if item.id != preset.id] + [preset]
        self._write(items)
        self._items = items
        return preset

    def rename(self, preset_id, name):
        preset = self.get(preset_id)
        return self.save(name, preset.sources, preset.id)

    def _write(self, items):
        temporary = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n',
                                             dir=self.path.parent, prefix='.presets-', suffix='.tmp', delete=False) as handle:
                temporary = Path(handle.name)
                json.dump({'presets': [{'id': p.id, 'name': p.name, 'sources': list(p.sources)} for p in items]},
                          handle, ensure_ascii=False, indent=2)
                handle.write('\n');handle.flush();os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        except OSError as exc:
            raise PresetError(f'预设保存失败，原文件未覆盖：{exc}') from exc
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
