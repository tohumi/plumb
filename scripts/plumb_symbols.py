"""Optional ast-grep adapter. Read only supplied bytes, never project config or rules."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


_EXTENSIONS = {
    'bash': 'sh bash', 'c': 'c h', 'cpp': 'cpp cc cxx hpp hxx hh ipp tpp', 'csharp': 'cs csx',
    'css': 'css', 'dart': 'dart', 'elixir': 'ex exs', 'go': 'go', 'haskell': 'hs',
    'hcl': 'hcl tf tfvars', 'html': 'html htm', 'java': 'java',
    'javascript': 'js jsx mjs cjs', 'json': 'json', 'kotlin': 'kt kts', 'lua': 'lua',
    'nix': 'nix', 'php': 'php phtml', 'ruby': 'rb rake gemspec', 'rust': 'rs',
    'scala': 'scala sc', 'solidity': 'sol', 'swift': 'swift', 'tsx': 'tsx',
    'typescript': 'ts mts cts', 'yaml': 'yaml yml', 'zig': 'zig',
}
_LANG = {ext: lang for lang, extensions in _EXTENSIONS.items() for ext in extensions.split()}

# Some parsers have no built-in outline. Capture the name and the enclosing definition.
_NAME = {'field': 'name', 'pattern': '$NAME'}
_FUNCTION = {'kind': 'function_definition', 'has': _NAME}
_DECLARATION = {'kind': 'function_declaration', 'has': _NAME}
_RULES = {
    'bash': _FUNCTION, 'scala': _FUNCTION, 'solidity': _FUNCTION,
    'zig': _DECLARATION, 'lua': _DECLARATION,
    'haskell': {'kind': 'function', 'has': _NAME},
    'dart': {'kind': 'function_declaration', 'has': {'field': 'signature', 'has': _NAME}},
    'elixir': {'kind': 'call', 'all': [
        {'has': {'field': 'target', 'regex': '^defp?$'}},
        {'has': {'kind': 'arguments', 'has': {'kind': 'call', 'has': {'field': 'target', 'pattern': '$NAME'}}}},
    ]},
    'nix': {'kind': 'binding', 'has': {'field': 'attrpath', 'pattern': '$NAME'}},
    'json': {'kind': 'pair', 'has': {'field': 'key', 'pattern': '$NAME'}},
    'yaml': {'kind': 'block_mapping_pair', 'has': {'field': 'key', 'pattern': '$NAME'}},
    'hcl': {'kind': 'block', 'has': {'kind': 'string_lit', 'pattern': '$NAME'}},
    'css': {'kind': 'rule_set', 'has': {'kind': 'selectors', 'pattern': '$NAME'}},
    'html': {'kind': 'element', 'has': {'kind': 'start_tag', 'has': {'kind': 'attribute', 'all': [
        {'has': {'kind': 'attribute_name', 'regex': '^id$'}},
        {'has': {'kind': 'quoted_attribute_value', 'has': {'kind': 'attribute_value', 'pattern': '$NAME'}}},
    ]}}},
}
_MEMBERS = {
    'go': {'kind': 'method_declaration', 'all': [
        {'has': _NAME},
        {'has': {'field': 'receiver', 'has': {'kind': 'type_identifier', 'pattern': '$OWNER', 'stopBy': 'end'}}},
    ]},
    'cpp': {'kind': 'function_definition',
            'has': {'field': 'declarator', 'has': {'field': 'declarator', 'pattern': '$NAME'}},
            'inside': {'any': [{'kind': 'class_specifier'}, {'kind': 'struct_specifier'}],
                       'has': {'field': 'name', 'pattern': '$OWNER'}, 'stopBy': 'end'}},
}


def _definitions(items, prefix=''):
    for item in items:
        name = item.get('name')
        if name and not item.get('isImport'):
            qualified = prefix + name
            yield qualified, item
            yield from _definitions(item.get('members', []), qualified + '.')


def _captures(matches, lang):
    for match in matches:
        captures = match['metaVariables']['single']
        name = captures['NAME']['text']
        if 'OWNER' in captures:
            name = captures['OWNER']['text'] + '.' + name
        elif lang in ('json', 'yaml', 'hcl') and name[:1] in ('"', "'") and name.endswith(name[0]):
            name = name[1:-1]
        elif lang == 'css' and name.startswith(('.', '#')):
            name = name[1:]
        yield name, match


def symbol_hashes(path, data, qualified):
    """Index unique AST ranges. Missing tools, ambiguity and invalid output keep file tracking."""
    lang = _LANG.get(Path(path).suffix[1:].lower())
    executable = shutil.which('ast-grep') if lang else None
    if not executable or not os.path.isabs(executable):
        return {}
    rule = _MEMBERS.get(lang) if qualified and lang in _MEMBERS else _RULES.get(lang)
    if rule:
        # Scan JSON includes the complete source line per match. Avoid minified input.
        if len(data) > 512 * 1024 or any(len(line) > 8192 for line in data.split(b'\n')):
            return {}
        spec = dict(id='plumb', language=lang, rule=rule)
        args = ['scan', '--inline-rules', json.dumps(spec)]
    else:
        args = ['outline', '--lang', lang, '--items', 'structure']
    try:
        data.decode('utf-8')
        result = subprocess.run(
            [executable, *args, '--stdin', '--json=compact', '--config', os.devnull,
             '--custom-languages', 'ignore'],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=4, check=True,
        )
        rows = json.loads(result.stdout)
        entries = _captures(rows, lang) if rule else _definitions(rows[0]['items'])
        hashes = {}
        for name, item in entries:
            offsets = item['range']['byteOffset']
            start, end = offsets['start'], offsets['end']
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(data):
                return {}
            hashes[name] = None if name in hashes else hashlib.sha256(data[start:end]).hexdigest()
        return hashes
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError,
            TypeError, AttributeError, RecursionError):
        return {}
