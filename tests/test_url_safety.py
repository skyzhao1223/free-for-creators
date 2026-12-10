"""Offline SSRF regressions: run real urllib/http.client policy and pinned transport.

Only DNS, socket I/O and TLS wrapping are replaced. No internal/public connection is
made, and no mock probe/check_one is used to make an unsafe destination appear safe.
License: CC0.
"""
import io
import os
import socket
import ssl
import sys
import unittest
from contextlib import contextmanager
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import linkcheck

PUBLIC = "93.184.216.34"
PUBLIC6 = "2606:4700:4700::1111"
URL = "https://example.com/page"


def answer(ip):
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    sockaddr = (ip, 443, 0, 0) if family == socket.AF_INET6 else (ip, 443)
    return (family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr)


def response(status=200, location=None):
    body = b"<title>Example</title>" if status == 200 else b""
    lines = ["HTTP/1.1 %d Test" % status, "Content-Length: %d" % len(body)]
    if location is not None:
        lines.append("Location: " + location)
    return ("\r\n".join(lines) + "\r\n\r\n").encode() + body


@contextmanager
def network(dns=None, responses=None, peer=None):
    """Real request pipeline, deterministic fake wire; socket.connect stays observable."""
    packets = iter(responses or [response()])
    sockets = []

    def make_socket(*_):
        sock = mock.Mock()
        sock.connect.side_effect = lambda target: setattr(sock, "target", target)
        sock.getpeername.side_effect = lambda: peer or sock.target
        sock.makefile.side_effect = lambda *_: io.BytesIO(next(packets))
        sockets.append(sock)
        return sock

    ctx = ssl.create_default_context()
    # Retain a genuinely verifying context. Replace only its wire handshake.
    with mock.patch.object(linkcheck.socket, "getaddrinfo", side_effect=dns or (lambda *_: [answer(PUBLIC)])) as resolver, \
         mock.patch.object(linkcheck.socket, "socket", side_effect=make_socket) as factory, \
         mock.patch.object(linkcheck.ssl, "create_default_context", return_value=ctx), \
         mock.patch.object(ctx, "wrap_socket", side_effect=lambda sock, **_: sock) as tls:
        yield resolver, factory, sockets, tls, ctx


class UnicodeTransportTests(unittest.TestCase):
    IRI = "https://例子.中国/路径/%E4%B8%AD?查询=值&escaped=%2F#章节"
    HOST = "xn--fsqu00a.xn--fiqs8s"
    TARGET = "/%E8%B7%AF%E5%BE%84/%E4%B8%AD?%E6%9F%A5%E8%AF%A2=%E5%80%BC&escaped=%2F"

    def test_unicode_host_path_query_use_ascii_dns_sni_host_and_utf8_request_target(self):
        with network() as (dns, _, sockets, tls, _):
            self.assertEqual(linkcheck.check_one(self.IRI, strict_public=True), ("ok", "200"))
            dns.assert_called_once_with(self.HOST, 443, 0, socket.SOCK_STREAM)
            self.assertEqual(tls.call_args.kwargs["server_hostname"], self.HOST)
            request = b"".join(call.args[0] for call in sockets[0].sendall.call_args_list)
            self.assertIn(("Host: %s\r\n" % self.HOST).encode(), request)
            self.assertTrue(request.startswith(("GET %s HTTP/1.1\r\n" % self.TARGET).encode()))
            self.assertNotIn(b"%25E4", request)
            self.assertNotIn(b"%252F", request)
            self.assertNotIn(b"#", request)

    def test_unicode_redirect_location_is_normalized_before_urllib_quoting_and_transport(self):
        # HTTP headers on the wire are Latin-1; supply an already-decoded Unicode
        # Location directly to the real redirect handler, then run its real HTTPS path.
        for code in (301, 302, 303, 307, 308):
            with self.subTest(code=code), network() as (dns, _, sockets, tls, ctx):
                opener = linkcheck.public_opener(ctx)
                handler = next(h for h in opener.handlers if isinstance(h, linkcheck.PublicRedirect))
                req = linkcheck.urllib.request.Request(URL)
                req.timeout = linkcheck.TIMEOUT # normally set by OpenerDirector.open
                with handler.http_error_302(req, io.BytesIO(), code, "Redirect",
                                            {"location": self.IRI}) as result:
                    self.assertEqual(result.status, 200)
                    self.assertEqual(result.geturl(), linkcheck.normalize_public_url(self.IRI))
                dns.assert_called_once_with(self.HOST, 443, 0, socket.SOCK_STREAM)
                self.assertEqual(tls.call_args.kwargs["server_hostname"], self.HOST)
                request = b"".join(call.args[0] for call in sockets[0].sendall.call_args_list)
                self.assertTrue(request.startswith(("GET %s HTTP/1.1\r\n" % self.TARGET).encode()))

    def test_idna_and_relative_redirects_share_the_same_resource_identity(self):
        target = "/%E8%B7%AF%E5%BE%84?query=%E5%80%BC"
        with network(responses=[response(302, "https://%s%s" % (self.HOST, target)),
                                response(308, "/final?query=%2F"), response()]) as (dns, _, _, tls, _):
            status, detail = linkcheck.check_one(self.IRI, strict_public=True)
            self.assertEqual(status, "ok")
            self.assertIn("https://%s/final?query=%%2F" % self.HOST, detail)
            self.assertEqual(dns.call_count, 3)
            self.assertTrue(all(c.args[0] == self.HOST for c in dns.call_args_list))
            self.assertTrue(all(c.kwargs["server_hostname"] == self.HOST for c in tls.call_args_list))

    def test_pr_report_preserves_original_resource_iri(self):
        import pr_linkcheck
        with mock.patch.dict(os.environ, {"BASE_REF": "base", "PR_REF": "head"}), \
             mock.patch.object(pr_linkcheck, "assert_head_is_pinned"), \
             mock.patch.object(pr_linkcheck, "urls_at", side_effect=[{}, {self.IRI: ("fonts", "Example", False)}]), \
             mock.patch.object(pr_linkcheck, "write_report") as report, \
             mock.patch.object(pr_linkcheck, "set_output"), network():
            self.assertEqual(pr_linkcheck.main(), 0)
            self.assertIn("[Example](%s)" % self.IRI, report.call_args.args[0])
            self.assertNotIn("another domain", report.call_args.args[0])
            self.assertNotIn(self.HOST, report.call_args.args[0])


class URLPolicyTests(unittest.TestCase):
    def test_normal_https_and_public_ipv6(self):
        for url in (URL, "https://example.com:443/", "https://EXAMPLE.com/",
                    "https://example.com./", "https://[" + PUBLIC6 + "]/", "https://" + PUBLIC + "/"):
            with self.subTest(url=url):
                linkcheck.validate_public_url(url)

    def test_unsafe_syntax_and_literal_destinations_fail_before_any_network(self):
        urls = ["http://example.com/", "ftp://example.com/", "file:///etc/passwd",
                "data:text/html,hello", "https://user@example.com/", "https://user:pass@example.com/",
                "https://example.com:80/", "https://example.com:8443/", "https://example.com:0/",
                "https://example.com:0443/", "https://example.com:/", "https://example.com:bad/",
                "https://[::1]/", "https://[fe80::1%25en0]/", "https://%31%32%37.0.0.1/",
                " https://example.com/", "https://example.com/\n", "https://example.com\\@localhost/",
                "https://[bad]/", "https:///path"]
        for ip in ("127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.0.1", "169.254.169.254",
                   "0.0.0.0", "100.64.0.1", "192.0.0.8", "192.88.99.1", "192.0.2.1",
                   "198.18.0.1", "224.0.0.1", "240.0.0.1"):
            urls.append("https://%s/" % ip)
        for ip in ("::", "::1", "fc00::1", "fe80::1", "ff02::1", "2001:db8::1",
                   "::ffff:127.0.0.1", "::ffff:8.8.8.8", "64:ff9b::7f00:1", "2002:7f00:1::",
                   "2001:20::1", "3fff::1"):
            urls.append("https://[%s]/" % ip)
        with mock.patch.object(linkcheck.socket, "getaddrinfo") as dns, \
             mock.patch.object(linkcheck.socket, "socket") as sock:
            for url in urls:
                with self.subTest(url=url):
                    status, detail = linkcheck.check_one(url, strict_public=True)
                    self.assertEqual(status, "broken")
                    self.assertIn("unsafe URL", detail)
            dns.assert_not_called()
            sock.assert_not_called()


class DNSPinTests(unittest.TestCase):
    def test_private_or_mixed_dns_answers_never_connect(self):
        for ip in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "100.64.0.1", "192.0.2.1",
                   "::1", "fc00::1", "fe80::1", "2001:db8::1", "::ffff:127.0.0.1"):
            for answers in ([answer(ip)], [answer(PUBLIC), answer(ip)]):
                with self.subTest(ip=ip, mixed=len(answers) > 1), \
                     network(dns=lambda *_, values=answers: values) as (_, factory, _, _, _):
                    status, detail = linkcheck.check_one(URL, strict_public=True)
                    self.assertEqual(status, "broken")
                    self.assertIn("non-public", detail)
                    factory.assert_not_called()

    def test_rebinding_cannot_trigger_a_second_hostname_resolution(self):
        calls = []

        def rebinding(host, *_):
            calls.append(host)
            return [answer(PUBLIC if len(calls) == 1 else "127.0.0.1")]

        with network(dns=rebinding) as (dns, _, sockets, tls, ctx):
            self.assertEqual(linkcheck.check_one(URL, strict_public=True)[0], "ok")
            dns.assert_called_once_with("example.com", 443, 0, socket.SOCK_STREAM)
            sockets[0].connect.assert_called_once_with((PUBLIC, 443))
            tls.assert_called_once_with(sockets[0], server_hostname="example.com")
            self.assertTrue(ctx.check_hostname)
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
            request = b"".join(call.args[0] for call in sockets[0].sendall.call_args_list)
            self.assertIn(b"Host: example.com\r\n", request)

    def test_public_ipv6_uses_numeric_sockaddr_and_original_sni(self):
        with network(dns=lambda *_: [answer(PUBLIC6)]) as (_, _, sockets, tls, _):
            self.assertEqual(linkcheck.check_one(URL, strict_public=True)[0], "ok")
            sockets[0].connect.assert_called_once_with((PUBLIC6, 443, 0, 0))
            self.assertEqual(tls.call_args.kwargs["server_hostname"], "example.com")

    def test_unexpected_peer_fails_before_tls_or_http(self):
        for peer in (("127.0.0.1", 443), ("8.8.8.8", 443), (PUBLIC, 80)):
            with self.subTest(peer=peer), network(peer=peer) as (_, _, sockets, tls, _):
                self.assertEqual(linkcheck.check_one(URL, strict_public=True)[0], "broken")
                tls.assert_not_called()
                sockets[0].sendall.assert_not_called()
                sockets[0].close.assert_called()

    def test_each_new_connection_revalidates_even_the_same_host(self):
        calls = []

        def dns(*_):
            calls.append(1)
            return [answer(PUBLIC if len(calls) == 1 else "10.0.0.1")]

        with network(dns=dns, responses=[response(302, "/other")]) as (_, factory, _, _, _):
            status, detail = linkcheck.check_one(URL, strict_public=True)
            self.assertEqual(status, "broken")
            self.assertIn("non-public", detail)
            self.assertEqual(factory.call_count, 1)
            self.assertEqual(len(calls), 2)

    def test_obfuscated_ipv4_literals_are_still_subject_to_dns_address_policy(self):
        for host in ("127.1", "2130706433", "0x7f000001", "0177.0.0.1", "localhost"):
            with self.subTest(host=host), network(dns=lambda *_: [answer("127.0.0.1")]) as (_, factory, _, _, _):
                self.assertEqual(linkcheck.check_one("https://%s/" % host, strict_public=True)[0], "broken")
                factory.assert_not_called()

    def test_public_ipv6_literal_keeps_tls_identity_and_bracketed_host_header(self):
        with network(dns=lambda *_: [answer(PUBLIC6)]) as (_, _, sockets, tls, _):
            self.assertEqual(linkcheck.check_one("https://[%s]/" % PUBLIC6, strict_public=True)[0], "ok")
            self.assertEqual(tls.call_args.kwargs["server_hostname"], PUBLIC6)
            request = b"".join(call.args[0] for call in sockets[0].sendall.call_args_list)
            self.assertIn(("Host: [%s]\r\n" % PUBLIC6).encode(), request)

    def test_dns_failure_remains_broken(self):
        with network(dns=mock.Mock(side_effect=socket.gaierror(-2, "Name or service not known"))):
            self.assertEqual(linkcheck.check_one(URL, strict_public=True)[0], "broken")


class RedirectAndHandlerTests(unittest.TestCase):
    def test_every_redirect_code_is_checked_before_next_request(self):
        targets = ("https://127.0.0.1/", "https://[::1]/", "http://example.com/",
                   "file:///etc/passwd", "ftp://example.com/x", "data:text/plain,hello",
                   "https://user@example.com/", "https://example.com:8443/")
        for code in (301, 302, 303, 307, 308):
            for target in targets:
                with self.subTest(code=code, target=target), \
                     network(responses=[response(code, target)]) as (dns, factory, _, _, _):
                    status, detail = linkcheck.check_one(URL, strict_public=True)
                    self.assertEqual(status, "broken")
                    self.assertIn("unsafe URL", detail)
                    self.assertEqual(dns.call_count, 1)
                    self.assertEqual(factory.call_count, 1)

    def test_safe_relative_redirects_still_work(self):
        for code in (301, 302, 303, 307, 308):
            with self.subTest(code=code), network(responses=[response(code, "/other"), response()]):
                status, detail = linkcheck.check_one(URL, strict_public=True)
                self.assertEqual(status, "ok")
                self.assertIn("https://example.com/other", detail)

    def test_second_hop_cannot_hide_an_internal_destination(self):
        with network(responses=[response(302, "/next"), response(308, "https://169.254.169.254/")]) as (dns, _, _, _, _):
            status, detail = linkcheck.check_one(URL, strict_public=True)
            self.assertEqual(status, "broken")
            self.assertIn("non-public", detail)
            self.assertEqual(dns.call_count, 2)

    def test_redirect_dns_destination_is_checked_not_just_its_name(self):
        with network(dns=lambda host, *_: [answer(PUBLIC if host == "example.com" else "10.0.0.1")],
                     responses=[response(302, "https://evil.example/")]) as (_, factory, _, _, _):
            self.assertEqual(linkcheck.check_one(URL, strict_public=True)[0], "broken")
            self.assertEqual(factory.call_count, 1)

    def test_no_proxy_or_non_https_handlers_are_installed(self):
        opener = linkcheck.public_opener(ssl.create_default_context())
        for scheme in ("http", "file", "ftp", "data"):
            self.assertNotIn(scheme, opener.handle_open)
        self.assertFalse(any(isinstance(h, linkcheck.urllib.request.ProxyHandler) for h in opener.handlers))
        with mock.patch.object(linkcheck.urllib.request, "getproxies", side_effect=AssertionError("must not read proxies")), \
             mock.patch.dict(os.environ, {"HTTPS_PROXY": "http://127.0.0.1:7897"}), network() as (dns, _, _, _, _):
            self.assertEqual(linkcheck.check_one(URL, strict_public=True)[0], "ok")
            self.assertEqual(dns.call_args.args[0], "example.com")

    def test_weekly_opener_retains_default_proxy_semantics_and_no_proxy_flag(self):
        fake_response = mock.MagicMock()
        fake_response.__enter__.return_value = fake_response
        fake_response.status = 200
        fake_response.geturl.return_value = URL
        fake_response.read.return_value = b"<title>Example</title>"
        for no_proxy in (False, True):
            with self.subTest(no_proxy=no_proxy), \
                 mock.patch.object(linkcheck, "NO_PROXY", no_proxy), \
                 mock.patch.object(linkcheck.urllib.request, "build_opener") as build:
                build.return_value.open.return_value = fake_response
                self.assertEqual(linkcheck.probe(URL, "GET")[0], 200)
                handlers = build.call_args.args
                proxies = [h for h in handlers if isinstance(h, linkcheck.urllib.request.ProxyHandler)]
                self.assertEqual(len(proxies), int(no_proxy))
                if no_proxy:
                    self.assertEqual(proxies[0].proxies, {})

    def test_proxy_tunnel_is_rejected_before_dns(self):
        conn = linkcheck.PublicHTTPSConnection("example.com")
        conn.set_tunnel("localhost")
        with mock.patch.object(linkcheck.socket, "getaddrinfo") as dns:
            with self.assertRaises(linkcheck.UnsafeURLError):
                conn.connect()
            dns.assert_not_called()


if __name__ == "__main__":
    unittest.main()
