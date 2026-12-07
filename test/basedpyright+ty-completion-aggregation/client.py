#!/usr/bin/env python
"""
Test client for basedpyright + ty servers.
Tests multi-server completion support.
"""

import asyncio

from test2 import LspTestEndpoint, log, run_client, scaled_timeout


async def main():
    """Test multi-server completions with real servers."""

    client = await LspTestEndpoint.create()

    # Initialize with completion capabilities
    completion_caps = {
        'textDocument': {
            'completion': {
                'dynamicRegistration': False,
                'completionItem': {
                    'snippetSupport': True,
                    'deprecatedSupport': True,
                    'resolveSupport': {
                        'properties': [
                            'documentation',
                            'details',
                            'additionalTextEdits',
                        ]
                    },
                    'tagSupport': {'valueSet': [1]},
                    'insertReplaceSupport': True,
                },
                'contextSupport': True,
            }
        }
    }

    init_response = await client.initialize(capabilities=completion_caps)

    # Verify completionProvider is present
    capabilities = init_response.get('result', {}).get('capabilities', {})
    assert capabilities.get('completionProvider'), (
        "Expected completionProvider in merged capabilities"
    )
    log(
        "client",
        f"Got completionProvider: {capabilities.get('completionProvider')}",
    )

    # Open a test document
    await client.did_open(
        'file:///tmp/test.py', 'import sys\n\nsys.', version=0
    )

    # Request completions at position after "sys.".  A cold
    # basedpyright can miss rass's aggregation timeout, leaving only
    # ty's items, so retry until basedpyright's show up.
    loop = asyncio.get_running_loop()
    deadline = loop.time() + scaled_timeout(20)
    probe = None
    while probe is None:
        # Read completion response
        comp_response = await client.ask(
            'textDocument/completion',
            {
                'textDocument': {'uri': 'file:///tmp/test.py'},
                'position': {'line': 2, 'character': 4},
                'context': {'triggerKind': 2, 'triggerCharacter': '.'},
            },
        )
        result = comp_response['result']
        items = result.get('items', [])

        log("client", f"Got {len(items)} completion items")
        assert len(items) > 0, "Expected at least one completion item"

        # Check if items have data fields (should be stashed)
        items_with_data = [item for item in items if 'data' in item]
        log("client", f"Found {len(items_with_data)} items with data fields")

        # Find an item without detail to resolve (basedpyright items lack detail)
        probe = next(
            (item for item in items if 'data' in item and 'detail' not in item),
            None,
        )
        if probe is None:
            assert loop.time() < deadline, (
                "Expected to find at least one item with data but no detail"
            )
            log("client", "No basedpyright items yet, retrying")
    log("client", f"Found item to resolve: {probe['label']}")

    # Send completionItem/resolve request
    resolve_response = await client.ask('completionItem/resolve', probe)
    resolved_item = resolve_response['result']

    log("client", f"Resolved item: {resolved_item['label']}")

    # Check that the resolved item now has detail or documentation
    assert resolved_item.get('detail') or resolved_item.get('documentation'), (
        f"Expected detail or documentation in resolved item, got: {resolved_item}"
    )
    log("client", "Successfully resolved item with additional info")

    # Test '[' trigger character (only basedpyright supports this)
    await client.did_open(
        'file:///tmp/test2.py', 'x = {"result" = 42}\nx[\n', version=0
    )

    # Request completions with '[' trigger
    bracket_response = await client.ask(
        'textDocument/completion',
        {
            'textDocument': {'uri': 'file:///tmp/test2.py'},
            'position': {'line': 1, 'character': 2},
            'context': {'triggerKind': 2, 'triggerCharacter': '['},
        },
    )
    bracket_items = bracket_response['result'].get('items', [])

    log("client", f"Got {len(bracket_items)} items for '[' trigger")

    # Should only get items from basedpyright (ty doesn't support '[')
    # FIXME: we verify it is indeed so from the logs, but
    # unfortunately, there's not much I can assert here. Also
    # basedpyright in this test answers with a bucketload of
    # irrelevant completions, but in the same environment with a real
    # client it responds with just one completion. Investigate this.

    await client.byebye()


run_client(main)
