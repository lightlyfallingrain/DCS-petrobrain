"""Startup URL print for the pilot brief page (DCS World video game add-on)."""

from service.__main__ import brief_page_urls


def test_specific_host_prints_that_host() -> None:
    assert brief_page_urls("127.0.0.1", 7802, "192.168.1.9") == [
        "http://127.0.0.1:7802/"
    ]


def test_wildcard_host_prints_localhost_and_lan_ip() -> None:
    assert brief_page_urls("0.0.0.0", 7802, "192.168.1.9") == [
        "http://localhost:7802/",
        "http://192.168.1.9:7802/",
    ]


def test_wildcard_host_without_lan_ip_prints_localhost_only() -> None:
    assert brief_page_urls("0.0.0.0", 7802, None) == ["http://localhost:7802/"]
