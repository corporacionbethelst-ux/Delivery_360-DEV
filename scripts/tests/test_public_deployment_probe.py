"""Exact HTTPS boundaries, real trust/hostname checks and no redirect/credential replay."""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import ssl
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from scripts import public_deployment_probe as gate
from scripts.tests.tls_fixtures import tls_material, write_test_ca

REVISION="a"*40
HOST="app.delivery360.com"


class LocalHTTPS:
    def __enter__(self):
        self.directory=tempfile.TemporaryDirectory()
        root=Path(self.directory.name); data=tls_material()
        self.ca=write_test_ca(root)
        certificate=root/"chain.pem"; key=root/"key.pem"
        certificate.write_bytes(data["chain"]); key.write_bytes(data["key"]); key.chmod(0o600)
        self.requests=[]; self.redirect=False
        fixture=self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                fixture.requests.append((self.path,dict(self.headers)))
                if fixture.redirect:
                    self.send_response(302); self.send_header("Location","https://foreign.invalid/private")
                    self.end_headers(); return
                status,content,body=(200,"text/html",b"<!DOCTYPE html><html>Login</html>") if self.path=="/login" else (401,"application/json",b'{"detail":"Not authenticated"}')
                self.send_response(status); self.send_header("Content-Type",content)
                self.send_header("Content-Length",str(len(body)))
                self.send_header("Set-Cookie","private-marker=never-replay")
                self.end_headers(); self.wfile.write(body)
            def log_message(self,*args): pass
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.load_cert_chain(certificate,key)
        self.server.socket=context.wrap_socket(self.server.socket,server_side=True)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        return self

    def factory(self,host,**options):
        # Route only the test TCP transport to loopback; retain real SNI and hostname verification.
        connection=http.client.HTTPSConnection(host,**options)
        port=self.server.server_port
        connection._create_connection=lambda address,timeout,source_address=None: socket.create_connection(("127.0.0.1",port),timeout=timeout)
        return connection

    def __exit__(self,*args):
        self.server.shutdown(); self.server.server_close(); self.thread.join(2)
        self.directory.cleanup()


class PublicDeploymentProbeTests(unittest.TestCase):
    def fake(self,statuses=(200,401),types=("text/html; charset=utf-8","application/json"),bodies=(b"<!doctype html><html>",b'{"detail":"Not authenticated"}')):
        connections=[]
        for status,content,body in zip(statuses,types,bodies):
            response=Mock(status=status)
            response.getheader.return_value=content; response.read.return_value=body
            connection=Mock(); connection.getresponse.return_value=response
            connections.append(connection)
        return Mock(side_effect=connections),connections

    def test_exact_statuses_send_no_credentials_cookies_or_redirect_requests(self):
        factory,connections=self.fake()
        report=gate.probe("production",HOST,REVISION,connection_factory=factory)
        self.assertEqual(report["statuses"],{"login":200,"auth_me":401})
        self.assertFalse(report["production_accepted"])
        self.assertFalse(report["redirects_followed"])
        self.assertFalse(report["authenticated_requests"])
        for call in factory.call_args_list:
            self.assertEqual(call.args,(HOST,))
            self.assertEqual(call.kwargs["port"],443)
            self.assertEqual(call.kwargs["timeout"],15)
            self.assertTrue(call.kwargs["context"].check_hostname)
            self.assertEqual(call.kwargs["context"].verify_mode,ssl.CERT_REQUIRED)
        for connection in connections:
            method,path=connection.request.call_args.args
            self.assertEqual(method,"GET")
            headers=connection.request.call_args.kwargs["headers"]
            self.assertNotIn("Authorization",headers); self.assertNotIn("Cookie",headers)
            connection.close.assert_called_once()
            connection.getresponse.return_value.read.assert_called_once_with(gate.MAX_BODY+1)

    def test_redirect_and_wrong_login_status_stop_before_the_api_request(self):
        for status in (201,204,301,302,307,308,401,500):
            factory,connections=self.fake(statuses=(status,401))
            with self.subTest(status=status),self.assertRaises(ValueError):
                gate.probe("production",HOST,REVISION,connection_factory=factory)
            self.assertEqual(factory.call_count,1)
            connections[0].close.assert_called_once()

    def test_api_must_reject_exactly_401_with_json_detail(self):
        variants=(
            {"statuses":(200,200)},{"statuses":(200,403)},{"statuses":(200,302)},
            {"types":("text/html","text/plain")},
            {"bodies":(b"<html>Login",b'{"token":"PRIVATE-MARKER"}')},
            {"bodies":(b"<html>Login",b"PRIVATE-MARKER")},
            {"bodies":(b"<html>Login",b"x"*(gate.MAX_BODY+1))},
        )
        for change in variants:
            factory,_=self.fake(**change)
            with self.subTest(change=list(change)),self.assertRaises(ValueError) as raised:
                gate.probe("production",HOST,REVISION,connection_factory=factory)
            self.assertNotIn("PRIVATE-MARKER",str(raised.exception))

    def test_non_html_login_is_rejected_even_with_200(self):
        for content,body in (("application/json",b"{}"),("text/html",b"PRIVATE-MARKER")):
            factory,_=self.fake(types=(content,"application/json"),bodies=(body,b'{"detail":"no"}'))
            with self.assertRaises(ValueError): gate.probe("production",HOST,REVISION,connection_factory=factory)

    def test_timeout_and_tls_errors_are_redacted_and_connections_close(self):
        for error in (TimeoutError("PRIVATE-MARKER"),ssl.SSLCertVerificationError("PRIVATE-MARKER"),http.client.BadStatusLine("PRIVATE-MARKER")):
            factory,connections=self.fake(); connections[0].getresponse.side_effect=error
            with self.subTest(kind=type(error).__name__),self.assertRaises(ValueError) as raised:
                gate.probe("production",HOST,REVISION,connection_factory=factory)
            self.assertEqual(str(raised.exception),gate.ERROR)
            connections[0].close.assert_called_once()

    def test_invalid_destination_or_revision_never_opens_a_connection(self):
        for host,revision in (("localhost",REVISION),("https://app.delivery360.com",REVISION),("foreign.invalid",REVISION),(HOST,"short"),(HOST,"a"*40+"\n")):
            factory=Mock()
            with self.subTest(host=host),self.assertRaises(ValueError):
                gate.probe("production",host,revision,connection_factory=factory)
            factory.assert_not_called()

    def test_real_https_with_managed_trust_preserves_hostname_and_never_replays_cookie(self):
        with LocalHTTPS() as local,patch.dict(os.environ,{"SSL_CERT_FILE":local.ca}):
            result=gate.probe("production",HOST,REVISION,connection_factory=local.factory)
            self.assertTrue(result["tls_verified"])
            self.assertEqual([path for path,_ in local.requests],["/login","/api/v1/auth/me"])
            self.assertTrue(all("Cookie" not in headers and "Authorization" not in headers for _,headers in local.requests))
            self.assertNotIn("private-marker",json.dumps(result))

    def test_real_https_rejects_an_untrusted_chain(self):
        with LocalHTTPS() as local,patch.dict(os.environ,{"SSL_CERT_FILE":ssl.get_default_verify_paths().openssl_cafile}):
            with self.assertRaises(ValueError):
                gate.probe("production",HOST,REVISION,connection_factory=local.factory)
            self.assertEqual(local.requests,[])

    def test_real_https_rejects_a_trusted_certificate_for_another_hostname(self):
        with LocalHTTPS() as local,patch.dict(os.environ,{"SSL_CERT_FILE":local.ca}):
            with self.assertRaises(ValueError):
                gate.probe("production","other.delivery360.com",REVISION,connection_factory=local.factory)
            self.assertEqual(local.requests,[])

    def test_real_https_redirect_does_not_contact_the_target_or_claim_success(self):
        with LocalHTTPS() as local,patch.dict(os.environ,{"SSL_CERT_FILE":local.ca}):
            local.redirect=True
            with self.assertRaises(ValueError):
                gate.probe("production",HOST,REVISION,connection_factory=local.factory)
            self.assertEqual([path for path,_ in local.requests],["/login"])


if __name__=="__main__": unittest.main()
