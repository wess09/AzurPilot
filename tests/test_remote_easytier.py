"""Mobile-only EasyTier admission and data-plane constraints."""

import hashlib

from module.runtime.remote_easytier import authenticate, config, sign


def test_offer_requires_current_pairing():
    key = hashlib.sha256(b'mobile-test-token').digest()
    nonce = '19' * 16
    identity = {'clients': [{'hash': key.hex()}]}
    message = 'et1:' + nonce
    offer = message + ':' + sign(key, message)
    assert authenticate(identity, offer) == (key, nonce)
    assert authenticate(identity, offer.replace(nonce, '20' * 16)) is None
    assert authenticate({'clients': []}, offer) is None
    parallel = 'et2:' + nonce
    assert authenticate(identity, parallel + ':' + sign(key, parallel)) == (key, nonce)
    assert authenticate(identity, offer.replace('et1:', 'et2:')) is None


def test_isolated_overlay():
    cfg = config('test', 18443)
    assert cfg['flags']['no_tun'] and not cfg['flags']['p2p_only']
    assert not cfg['flags']['disable_relay_data']
    chain, = cfg['acl']['acl_v1']['chains']
    assert chain['default_action'] == 2
    rule, = chain['rules']
    assert rule['ports'] == ['18443']
    assert rule['source_ips'] == ['10.181.0.2/32']


def test_parallel_paths_allow_native_punching_with_different_preferences():
    flags = [config('test', 18443, lane)['flags'] for lane in (1, 2, 3, 4)]
    assert [(f['default_protocol'], f['enable_ipv6']) for f in flags] == [
        ('udp', True), ('udp', False), ('tcp', True), ('tcp', False)]
    for f in flags:
        assert not f['disable_udp_hole_punching'] and not f['disable_tcp_hole_punching']
        assert not f['disable_sym_hole_punching'] and not f['p2p_only'] and not f['disable_relay_data']
        assert f['need_p2p'] and f['latency_first']
