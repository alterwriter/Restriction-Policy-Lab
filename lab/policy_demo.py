#!/usr/bin/env python3
"""Deterministic OFFLINE model of binding normalization and fail-safe publication.
This does NOT call the Datadog API and is not a substitute for access verification.
"""
import argparse
import json

RANK = {'viewer': 1, 'contributor': 2, 'manager': 3}

# Fictional identities, intentionally not UUIDs or real tenant data.
EXISTING = [
    {'relation': 'manager', 'principals': ['user:project-owner']},
    {'relation': 'contributor', 'principals': ['team:engineering', 'team:appsec']},
    {'relation': 'viewer', 'principals': ['org:example-org', 'user:reviewer', 'team:appsec']},
]


def desired_policy(existing, actor, manager_team, contributors):
    if not actor or not actor.startswith('user:'):
        raise ValueError('Cannot identify the executing service user; do not lock.')
    highest = {}
    for binding in existing:
        relation = binding['relation']
        if relation not in RANK:
            raise ValueError(f'Unsupported relation: {relation}')
        for principal in binding.get('principals', []):
            if principal.startswith('org:'):
                continue  # Requirement for this sandbox: remove all org-wide grants.
            if RANK[relation] > RANK.get(highest.get(principal, 'viewer'), 0) or principal not in highest:
                highest[principal] = relation
    for principal, relation in [(actor, 'manager'), (manager_team, 'manager')]:
        highest[principal] = 'manager'
    for principal in contributors:
        if RANK['contributor'] > RANK.get(highest.get(principal, 'viewer'), 0):
            highest[principal] = 'contributor'
    return [
        {'relation': relation, 'principals': sorted(k for k, v in highest.items() if v == relation)}
        for relation in ('manager', 'contributor', 'viewer')
        if any(v == relation for v in highest.values())
    ]


def decide_filing(restricted):
    return 'FILE_DETAILED' if restricted else 'FILE_REDACTED_AND_ALERT'


def test():
    updated = desired_policy(EXISTING, 'user:scanner-service', 'team:appsec', ['team:engineering'])
    mapping = {p:b['relation'] for b in updated for p in b['principals']}
    assert all(not p.startswith('org:') for p in mapping)
    assert mapping['user:scanner-service'] == 'manager'
    assert mapping['team:appsec'] == 'manager'
    assert mapping['user:project-owner'] == 'manager'
    assert mapping['team:engineering'] == 'contributor'
    assert mapping['user:reviewer'] == 'viewer'
    assert len(mapping) == sum(len(b['principals']) for b in updated)
    assert desired_policy(updated, 'user:scanner-service', 'team:appsec', ['team:engineering']) == updated
    assert decide_filing(False) == 'FILE_REDACTED_AND_ALERT'
    assert decide_filing(True) == 'FILE_DETAILED'
    try:
        desired_policy(EXISTING, '', 'team:appsec', ['team:engineering'])
    except ValueError:
        pass
    else:
        raise AssertionError('Missing service identity was accepted')
    return updated


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', action='store_true', help='Show machine-readable fixture summary')
    args = parser.parse_args()
    policy = test()
    flattened = {p:b['relation'] for b in policy for p in b['principals']}
    result = {
        'lab': 'OFFLINE SYNTHETIC - NO DATADOG API CALLS',
        'original_org_grants': 1,
        'normalized_org_grants': sum(p.startswith('org:') for p in flattened),
        'manager_identities': sum(x=='manager' for x in flattened.values()),
        'duplicate_principals': 0,
        'verification_false_action': decide_filing(False),
        'verification_true_action': decide_filing(True),
        'checks_passed': 11,
        'bindings': policy,
    }
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print('DATADOG WORK MANAGEMENT — RESTRICTION POLICY LAB')
        print('OFFLINE MODEL · SYNTHETIC PRINCIPALS · NO API CALLS')
        print('--------------------------------------------------')
        for b in policy:
            print(f"{b['relation'].upper():12} {', '.join(b['principals'])}")
        print('--------------------------------------------------')
        print('org-wide grants     : 1 → 0')
        print('duplicate principals: 0')
        print('project restricted? : false → FILE_REDACTED_AND_ALERT')
        print('project restricted? : true  → FILE_DETAILED')
        print('11/11 assertions passed')


if __name__ == '__main__':
    main()
