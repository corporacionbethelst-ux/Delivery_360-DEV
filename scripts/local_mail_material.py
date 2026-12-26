"""Trusted certificate generation runs inside the existing isolated backend image."""

SCRIPT = r"""
import json,re,ssl,sys,ipaddress
from pathlib import Path
from datetime import datetime,timedelta,timezone
from cryptography import x509
from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from passlib.hash import bcrypt
p=json.load(sys.stdin)
assert re.fullmatch('[a-f0-9]{16}',p['instance'])
assert re.fullmatch('[A-Za-z0-9_-]{32,128}',p['password'])
assert re.fullmatch('mail-[a-f0-9]{16}',p['username'])
now=datetime.now(timezone.utc)
rootkey=rsa.generate_private_key(public_exponent=65537,key_size=3072)
key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
issuer=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Delivery360 local '+p['instance'])])
root=(x509.CertificateBuilder().subject_name(issuer).issuer_name(issuer).public_key(rootkey.public_key())
 .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=365))
 .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
 .add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=False,data_encipherment=False,key_agreement=False,key_cert_sign=True,crl_sign=True,encipher_only=None,decipher_only=None),critical=True)
 .sign(rootkey,hashes.SHA256()))
cert=(x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'test-mail')]))
 .issuer_name(issuer).public_key(key.public_key()).serial_number(x509.random_serial_number())
 .not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=365))
 .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
 .add_extension(x509.SubjectAlternativeName([x509.DNSName('test-mail'),x509.DNSName('localhost'),x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),critical=False)
 .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
 .add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=True,data_encipherment=False,key_agreement=False,key_cert_sign=False,crl_sign=False,encipher_only=None,decipher_only=None),critical=True)
 .sign(rootkey,hashes.SHA256()))
pem=lambda obj:obj.public_bytes(serialization.Encoding.PEM).decode()
roots=Path('/etc/ssl/certs/ca-certificates.crt').read_text()
assert len(roots)<1024*1024 and 'BEGIN CERTIFICATE' in roots
print(json.dumps({'root-ca.pem':pem(root),'smtp-cert.pem':pem(cert),
 'smtp-key.pem':key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()).decode(),
 'auth':p['username']+':'+bcrypt.hash(p['password'])+'\n','ca-bundle.pem':roots.rstrip()+'\n'+pem(root)}))
"""
