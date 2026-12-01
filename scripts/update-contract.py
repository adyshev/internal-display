"""Fixed public beta feed boundaries; no caller-supplied paths or architectures."""
CONTRACTS = {
    'arm64': {'compatibility': 'apple-silicon-portable-macos26-27-panel-v1',
              'prefix': '/updates/beta/', 'suffix': '', 'minimum': '26.0'},
    'x86_64': {'compatibility': 'intel-portable-macos12-dimming-v1',
               'prefix': '/updates/beta/intel/', 'suffix': '-Intel', 'minimum': '12.0'},
}
ORIGIN = 'https://updates.display.heet.me'


def contract_for(architecture):
    if architecture not in CONTRACTS:
        raise ValueError('Unsupported update architecture.')
    return CONTRACTS[architecture]


def architecture_for(compatibility):
    matches = [arch for arch, contract in CONTRACTS.items()
               if contract['compatibility'] == compatibility]
    if len(matches) != 1:
        raise ValueError('Unsupported update compatibility contract.')
    return matches[0]


def expected_info(source, architecture):
    contract = contract_for(architecture)
    result = dict(source)
    result['LSMinimumSystemVersion'] = contract['minimum']
    result['SUFeedURL'] = ORIGIN + contract['prefix'] + 'appcast.xml'
    result['IDUpdateDistributionReady'] = True
    return result
