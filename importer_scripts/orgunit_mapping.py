"""Optional leaf -> central org unit mapping applied before an import runs.

The central admin maintains ``config/orgunit_mapping/mapping.yaml``, keyed by the
leaf node's ``source_key``.  Each block lists rules that pin one org unit coming
from that leaf node's ``orgunit.csv`` onto an explicit central ``org_units``
record, placed under a named hierarchy.

``targetOrgUnitHierarchy`` lists ancestor names top first.  It may spell out
the full chain from the top level, or start part-way down at an org unit that
another rule in the same block places — ``["District-1"]`` then means "under
District-1, wherever the District-1 rule puts it" — see _complete_hierarchies.

If the file is missing or empty there is nothing to map and the importer keeps
its existing behaviour.

Top-level keys in RESERVED_KEYS are settings, not source keys.
``restricted_indicator_groups`` (import version 3) names groups of indicators
that only the listed sources may send — see load_indicator_restrictions.

A source block may set ``can_create_org_units: no``: that source is imported
last, creates no org units and finds each of its org units by name alone; its
mapping rules, if any, are ignored — see load_sources_without_org_unit_creation.
"""

import logging
import os
from dataclasses import dataclass, replace

import yaml

log = logging.getLogger(__name__)

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAPPING_PATH = os.getenv(
    'ORGUNIT_MAPPING_PATH',
    os.path.join(_REPO_ROOT, 'config', 'orgunit_mapping', 'mapping.yaml'),
).strip()

ID_SELECTOR = 'sourceOrgUnitId'
NAME_SELECTOR = 'sourceOrgUnitName'
TARGET_ID = 'targetOrgUnitId'
TARGET_NAME = 'targetOrgUnitName'
TARGET_HIERARCHY = 'targetOrgUnitHierarchy'
MAPPINGS = 'mappings'
CAN_CREATE_ORG_UNITS = 'can_create_org_units'
SOURCE_BLOCK_KEYS = frozenset({MAPPINGS, CAN_CREATE_ORG_UNITS})

RESTRICTED_GROUPS = 'restricted_indicator_groups'
GROUP_INDICATORS = 'indicators'
GROUP_ALLOWED_SOURCES = 'allowed_sources'
# Top-level keys that are settings, not leaf node source keys.
RESERVED_KEYS = frozenset({RESTRICTED_GROUPS})


class OrgUnitMappingError(ValueError):
    """Raised when mapping.yaml exists but cannot be used as written."""


@dataclass(frozen=True)
class MappingRule:
    """One rule from a source key's ``mappings`` list.

    Exactly one of the two source selectors is set; the other is None.
    The target is the central record with target_org_unit_id when that is set,
    created if it does not exist yet.  Without an id the target is found — or
    created — by target_org_unit_name at its position, or by the leaf org
    unit's own name when the rule only lists a hierarchy.

    Only the target fields a rule lists are applied: target_org_unit_name names
    a record being created (an existing record keeps its name) and
    target_org_unit_hierarchy sets its position (an empty tuple is the top
    level).  A field left out is None and changes nothing.
    Rules returned by load_mapping_config always hold the full ancestor chain
    from the top level, even where mapping.yaml lists only the nearest ones.
    """

    source_org_unit_id: int | None
    source_org_unit_name: str | None
    target_org_unit_id: int | None
    target_org_unit_name: str | None
    target_org_unit_hierarchy: tuple[str, ...] | None

    @property
    def target_level(self) -> int | None:
        """Level the hierarchy places the record at, or None when none is listed."""
        if self.target_org_unit_hierarchy is None:
            return None
        return len(self.target_org_unit_hierarchy) + 1

    def describe(self) -> str:
        if self.source_org_unit_id is not None:
            selector = f'{ID_SELECTOR}={self.source_org_unit_id}'
        else:
            selector = f'{NAME_SELECTOR}={self.source_org_unit_name!r}'
        if self.target_org_unit_id is None and self.target_org_unit_name is None:
            target = 'own name'
        elif self.target_org_unit_id is None:
            target = f'name {self.target_org_unit_name!r}'
        elif self.target_org_unit_name is None:
            target = f'id {self.target_org_unit_id}'
        else:
            target = f'id {self.target_org_unit_id} named {self.target_org_unit_name!r}'
        if self.target_org_unit_hierarchy is None:
            return f'[{selector} -> {target}]'
        under = ' > '.join(self.target_org_unit_hierarchy) or '(root)'
        return f'[{selector} -> {target} under {under}]'


def load_mapping_config(path: str | None = None) -> dict[str, list[MappingRule]]:
    """Read mapping.yaml into ``{source_key: [MappingRule, ...]}``.

    Returns an empty dict when the file is missing or empty, which turns the
    mapping step off; raises OrgUnitMappingError when it exists but is unusable.
    """
    path = path or MAPPING_PATH

    if not os.path.isfile(path):
        log.info('No org unit mapping file at %s — org units import unmapped.', path)
        return {}

    with open(path, 'r', encoding='utf-8') as mapping_file:
        try:
            raw = yaml.safe_load(mapping_file)
        except yaml.YAMLError as e:
            raise OrgUnitMappingError(f'{path} is not valid YAML: {e}') from e

    if not raw:
        log.info('Org unit mapping file %s is empty — org units import unmapped.', path)
        return {}

    if not isinstance(raw, dict):
        raise OrgUnitMappingError(
            f'{path}: top level must be a mapping of source_key -> rules'
        )

    config = {
        str(source_key): _parse_rules(path, str(source_key), block)
        for source_key, block in raw.items()
        if str(source_key) not in RESERVED_KEYS
    }

    log.info(
        'Loaded org unit mapping from %s — %s',
        path,
        ', '.join(f'{key}: {len(rules)} rule(s)' for key, rules in config.items()),
    )
    return config


@dataclass(frozen=True)
class IndicatorGroup:
    """Indicators that only allowed_sources may send.

    Indicator keys are lower-cased, as version 3 reads them case-insensitively;
    source keys are kept as written, like the source key blocks.
    """

    name: str
    indicators: frozenset[str]
    allowed_sources: frozenset[str]


@dataclass(frozen=True)
class IndicatorRestrictions:
    """Every restricted_indicator_groups entry; no groups restricts nothing."""

    groups: tuple[IndicatorGroup, ...] = ()

    def forbidden_for(self, source_key: str) -> dict[str, IndicatorGroup]:
        """Indicator -> group, for each indicator source_key may not send."""
        return {
            indicator: group
            for group in self.groups
            if source_key not in group.allowed_sources
            for indicator in group.indicators
        }


def load_indicator_restrictions(path: str | None = None) -> IndicatorRestrictions:
    """Read restricted_indicator_groups from mapping.yaml.

    Each group is ``<name>: {indicators: [...], allowed_sources: [...]}``; any
    number of groups may be listed.  A missing file or section restricts nothing.
    Raises OrgUnitMappingError when the section is present but unusable,
    including an indicator listed in more than one group.
    """
    path = path or MAPPING_PATH
    raw = _read_mapping_file(path)
    raw_groups = raw.get(RESTRICTED_GROUPS) if isinstance(raw, dict) else None
    if raw_groups is None:
        return IndicatorRestrictions()
    if not isinstance(raw_groups, dict):
        raise OrgUnitMappingError(
            f'{path}: {RESTRICTED_GROUPS} must be a mapping of group name -> '
            f'{{{GROUP_INDICATORS}, {GROUP_ALLOWED_SOURCES}}}'
        )

    groups = []
    owner: dict[str, str] = {}
    for name, block in raw_groups.items():
        where = f'{path}: {RESTRICTED_GROUPS}.{name}'
        group = _parse_group(str(name), block, where)
        for indicator in sorted(group.indicators):
            if indicator in owner:
                raise OrgUnitMappingError(
                    f'{where}: indicator {indicator!r} is already in group '
                    f'{owner[indicator]!r} — list each indicator in one group only'
                )
            owner[indicator] = group.name
        groups.append(group)

    if groups:
        log.info(
            'Loaded restricted indicator groups from %s — %s',
            path,
            '; '.join(
                f'{g.name}: {len(g.indicators)} indicator(s) for '
                f'{", ".join(sorted(g.allowed_sources)) or "no source"}'
                for g in groups
            ),
        )
    return IndicatorRestrictions(tuple(groups))


def load_sources_without_org_unit_creation(path: str | None = None) -> frozenset[str]:
    """Source keys whose block sets ``can_create_org_units: no``.

    Every other source may create org units.  The flag is checked by
    load_mapping_config, which runs first.
    """
    path = path or MAPPING_PATH
    raw = _read_mapping_file(path)
    if not isinstance(raw, dict):
        return frozenset()
    sources = frozenset(
        str(source_key)
        for source_key, block in raw.items()
        if str(source_key) not in RESERVED_KEYS
        and isinstance(block, dict)
        and not _can_create_org_units(block, f'{path}: {source_key}')
    )
    if sources:
        log.info(
            'Sources that may not create org units (imported last): %s',
            ', '.join(sorted(sources)),
        )
    return sources


def _can_create_org_units(block: dict, where: str) -> bool:
    """The source block's can_create_org_units flag; yes when it is left out.

    yes or no in any letter case, with or without quotes.
    """
    value = block.get(CAN_CREATE_ORG_UNITS, True)
    if isinstance(value, str):
        value = {'yes': True, 'no': False}.get(value.strip().lower(), value)
    if not isinstance(value, bool):
        raise OrgUnitMappingError(f'{where}.{CAN_CREATE_ORG_UNITS} must be yes or no, not {value!r}')
    return value


def _read_mapping_file(path: str):
    """The parsed YAML, or None when the file is missing."""
    if not os.path.isfile(path):
        return None
    with open(path, 'r', encoding='utf-8') as mapping_file:
        try:
            return yaml.safe_load(mapping_file)
        except yaml.YAMLError as e:
            raise OrgUnitMappingError(f'{path} is not valid YAML: {e}') from e


def _parse_group(name: str, block, where: str) -> IndicatorGroup:
    if not isinstance(block, dict):
        raise OrgUnitMappingError(
            f'{where} must be a mapping with {GROUP_INDICATORS} and {GROUP_ALLOWED_SOURCES}'
        )
    unknown = sorted(map(str, set(block) - {GROUP_INDICATORS, GROUP_ALLOWED_SOURCES}))
    if unknown:
        # A misspelt key would otherwise leave the group open to every source.
        raise OrgUnitMappingError(
            f'{where} has unknown key(s) {", ".join(unknown)} — only '
            f'{GROUP_INDICATORS} and {GROUP_ALLOWED_SOURCES} are allowed'
        )

    indicators = _text_list(block, GROUP_INDICATORS, where)
    if not indicators:
        raise OrgUnitMappingError(f'{where}.{GROUP_INDICATORS} must list at least one indicator')
    return IndicatorGroup(
        name=name,
        indicators=frozenset(indicator.lower() for indicator in indicators),
        allowed_sources=frozenset(_text_list(block, GROUP_ALLOWED_SOURCES, where)),
    )


def _text_list(block: dict, key: str, where: str) -> list[str]:
    """A required list of non-blank names; an empty list is allowed."""
    if key not in block:
        raise OrgUnitMappingError(f'{where} is missing {key}')
    raw = block[key]
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise OrgUnitMappingError(f'{where}.{key} must be a list')
    values = [_text(value) for value in raw]
    if None in values:
        raise OrgUnitMappingError(f'{where}.{key} has a blank entry')
    return values


def find_matching_rule(
    rules: list[MappingRule],
    leaf_org_unit_id: int,
    leaf_org_unit_name: str,
) -> MappingRule | None:
    """Match one org unit against its source key's rules.

    Every ID selector is tried before any name selector, so an ID rule wins over
    a name rule that would also match.  None means the org unit is not mapped and
    imports against the leaf node's own hierarchy.
    """
    by_id = (rule for rule in rules if rule.source_org_unit_id == leaf_org_unit_id)
    by_name = (rule for rule in rules if rule.source_org_unit_name == leaf_org_unit_name)
    return next(by_id, None) or next(by_name, None)


def _parse_rules(path: str, source_key: str, block) -> list[MappingRule]:
    if block is None:
        return []
    if not isinstance(block, dict):
        raise OrgUnitMappingError(
            f"{path}: '{source_key}' must be a mapping containing a 'mappings' list"
        )
    unknown = sorted(map(str, set(block) - SOURCE_BLOCK_KEYS))
    if unknown:
        # A misspelt can_create_org_units would otherwise leave the source creating org units.
        raise OrgUnitMappingError(
            f"{path}: '{source_key}' has unknown key(s) {', '.join(unknown)} — only "
            f"{MAPPINGS} and {CAN_CREATE_ORG_UNITS} are allowed"
        )
    can_create = _can_create_org_units(block, f'{path}: {source_key}')

    raw_rules = block.get(MAPPINGS) or []
    if not isinstance(raw_rules, list):
        raise OrgUnitMappingError(f"{path}: '{source_key}.mappings' must be a list")
    if raw_rules and not can_create:
        # Checked like any other rules, so a broken one is still reported, but not used:
        # this source finds its org units by name.
        log.info(
            "Ignoring %d mapping rule(s) of '%s': it has %s: no, so its org units are "
            'found by name',
            len(raw_rules), source_key, CAN_CREATE_ORG_UNITS,
        )

    where = f'{path}: {source_key}.mappings'
    rules = [
        _parse_rule(raw_rule, f'{where}[{position}]')
        for position, raw_rule in enumerate(raw_rules, start=1)
    ]
    return _complete_hierarchies(rules, where)


def _complete_hierarchies(rules: list[MappingRule], where: str) -> list[MappingRule]:
    """Give every rule its full ancestor chain from the top level.

    When the first name in a rule's targetOrgUnitHierarchy is the
    targetOrgUnitName of another rule in the same block that lists a hierarchy,
    that rule's ancestors are put in front, repeatedly up to the top level.

    A list is kept exactly as written — the meaning it had before partial lists
    were allowed — when:
      * no other rule targets its first name, or the only ones that do list no
        hierarchy (their position is not known until import);
      * it already starts with that rule's full path, e.g. a full chain, or a
        first name whose rule is at the top level;
      * the only rules with that name sit under this rule's own position, as
        when a region, district and facility share one name.

    Raises OrgUnitMappingError rather than guess when the first name matches
    rules at different positions, or when rules place each other in a loop.
    """
    completed: dict[int, tuple[str, ...] | None] = {}
    in_progress: list[int] = []

    def label(index: int) -> str:
        return f'mappings[{index + 1}] ({rules[index].target_org_unit_name!r})'

    def complete(index: int) -> tuple[str, ...] | None:
        if index not in completed:
            in_progress.append(index)
            try:
                completed[index] = completed_hierarchy(index)
            finally:
                in_progress.pop()
        return completed[index]

    def completed_hierarchy(index: int) -> tuple[str, ...] | None:
        rule = rules[index]
        hierarchy = rule.target_org_unit_hierarchy
        if not hierarchy:
            return hierarchy

        top = hierarchy[0]
        candidates = [
            other
            for other, candidate in enumerate(rules)
            if other != index
            and candidate.target_org_unit_name == top
            and candidate.target_org_unit_hierarchy is not None
            and not _same_target(candidate, rule)
        ]
        if any(
            _starts_with(hierarchy, rules[other].target_org_unit_hierarchy + (top,))
            for other in candidates
        ):
            return hierarchy

        own_path = (
            hierarchy + (rule.target_org_unit_name,)
            if rule.target_org_unit_name is not None
            else None
        )
        placements: dict[tuple[str, ...], list[int]] = {}
        for other in candidates:
            if other in in_progress:
                loop = in_progress[in_progress.index(other):] + [other]
                raise OrgUnitMappingError(
                    f'{where}: targetOrgUnitHierarchy entries place these rules '
                    f'under each other in a loop: {" -> ".join(map(label, loop))} '
                    '— list the full chain from the top level in one of them'
                )
            ancestors = complete(other)
            if own_path is not None and _starts_with(ancestors, own_path):
                continue
            if _starts_with(hierarchy, ancestors + (top,)):
                return hierarchy
            placements.setdefault(ancestors, []).append(other)

        if not placements:
            return hierarchy
        if len(placements) > 1:
            options = '; '.join(
                f'{" > ".join(ancestors + (top,))} by '
                f'{", ".join(map(label, others))}'
                for ancestors, others in placements.items()
            )
            raise OrgUnitMappingError(
                f'{where}[{index + 1}] starts targetOrgUnitHierarchy at {top!r}, '
                f'which rules place in more than one position ({options}) — '
                'list the full chain from the top level'
            )

        (ancestors, others), = placements.items()
        log.info(
            '%s[%d] targetOrgUnitHierarchy %s completed to %s from %s',
            where, index + 1, list(hierarchy), list(ancestors + hierarchy),
            label(others[0]),
        )
        return ancestors + hierarchy

    return [
        replace(rule, target_org_unit_hierarchy=complete(index))
        for index, rule in enumerate(rules)
    ]


def _same_target(first: MappingRule, second: MappingRule) -> bool:
    """True when two rules name the same org unit at the same written position."""
    return (
        first.target_org_unit_name == second.target_org_unit_name
        and first.target_org_unit_hierarchy == second.target_org_unit_hierarchy
    )


def _starts_with(names: tuple[str, ...], prefix: tuple[str, ...]) -> bool:
    return names[:len(prefix)] == prefix


def _parse_rule(raw_rule, where: str) -> MappingRule:
    if not isinstance(raw_rule, dict):
        raise OrgUnitMappingError(f'{where} must be a mapping')

    selectors = [key for key in (ID_SELECTOR, NAME_SELECTOR) if _text(raw_rule.get(key))]
    if len(selectors) != 1:
        raise OrgUnitMappingError(
            f'{where} sets {" and ".join(selectors) or "neither"} — exactly one of '
            f'{ID_SELECTOR} or {NAME_SELECTOR} is required'
        )

    target_org_unit_id = _optional_int(raw_rule, TARGET_ID, where)
    target_org_unit_name = _text(raw_rule.get(TARGET_NAME))
    target_org_unit_hierarchy = _parse_hierarchy(raw_rule, where)
    if (
        target_org_unit_id is None
        and target_org_unit_name is None
        and target_org_unit_hierarchy is None
    ):
        raise OrgUnitMappingError(
            f'{where} sets none of {TARGET_ID}, {TARGET_NAME} or {TARGET_HIERARCHY} '
            '— at least one is required'
        )

    return MappingRule(
        source_org_unit_id=_optional_int(raw_rule, ID_SELECTOR, where),
        source_org_unit_name=_text(raw_rule.get(NAME_SELECTOR)),
        target_org_unit_id=target_org_unit_id,
        target_org_unit_name=target_org_unit_name,
        target_org_unit_hierarchy=target_org_unit_hierarchy,
    )


def _parse_hierarchy(raw_rule: dict, where: str) -> tuple[str, ...] | None:
    raw_hierarchy = raw_rule.get(TARGET_HIERARCHY)
    if raw_hierarchy is None:
        return None
    if not isinstance(raw_hierarchy, list):
        raise OrgUnitMappingError(
            f'{where} {TARGET_HIERARCHY} must be a list of names, top first'
        )

    hierarchy = tuple(_text(ancestor) for ancestor in raw_hierarchy)
    if None in hierarchy:
        raise OrgUnitMappingError(f'{where} has a blank entry in {TARGET_HIERARCHY}')
    return hierarchy


def _text(value) -> str | None:
    """Normalise a scalar YAML value to non-empty stripped text, or None."""
    if value is None:
        return None
    return str(value).strip() or None


def _optional_int(raw_rule: dict, key: str, where: str) -> int | None:
    """Read a numeric field.  Org unit ids are integers, so "008" reads as 8."""
    text = _text(raw_rule.get(key))
    if text is None:
        return None
    try:
        return int(text)
    except ValueError:
        raise OrgUnitMappingError(f'{where} has a non-numeric {key} {text!r}') from None
