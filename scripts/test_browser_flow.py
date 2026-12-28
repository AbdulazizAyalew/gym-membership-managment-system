"""Real HTTP smoke test: seven web services, isolated SQLite databases, browser cookies.

No Docker, real member data or external payment provider is used.
"""
import http.cookiejar
from email import message_from_bytes, policy
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener

from aiosmtpd.controller import Controller

ROOT = Path(__file__).resolve().parent.parent
CORE_SERVICES = ('accounts', 'registration', 'approval', 'payments')
WORKSPACE_SERVICES = ('attendance', 'reports', 'issues')
SERVICES = CORE_SERVICES + WORKSPACE_SERVICES


class Mailbox:
    def __init__(self):
        self.messages = []
        self.available = True

    async def handle_DATA(self, server, session, envelope):
        if not self.available:
            return '451 Temporary delivery failure'
        self.messages.append(message_from_bytes(envelope.original_content, policy=policy.default))
        return '250 OK'


def browser():
    jar = http.cookiejar.CookieJar()
    return build_opener(HTTPCookieProcessor(jar)), jar


def visit(browser_state, url, data=None):
    opener, jar = browser_state
    headers = {'Accept': 'text/html'}
    if data is not None:
        token = next((cookie.value for cookie in jar if cookie.name == 'csrftoken'), '')
        headers['X-CSRFToken'] = token
    request = Request(url, data=urlencode(data).encode() if data is not None else None, headers=headers)
    try:
        response = opener.open(request, timeout=15)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, response.read().decode(), response.url


with tempfile.TemporaryDirectory(prefix='gym-browser-') as temporary:
    folders, ports, processes, logs = {}, {}, [], []
    for name in (*SERVICES, "smtp"):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            ports[name] = sock.getsockname()[1]
    urls = {name: f'http://127.0.0.1:{ports[name]}' for name in SERVICES}
    env = {**os.environ, 'DATABASE_ENGINE': 'sqlite', 'DJANGO_SECRET_KEY': 'browser-test-only',
           'DJANGO_DEBUG': 'true', 'NOTIFICATIONS_SERVICE_KEY': 'test-notifications-only',
           'EMAIL_HOST': '127.0.0.1', 'EMAIL_PORT': str(ports['smtp']), 'EMAIL_HOST_USER': '',
           'EMAIL_HOST_PASSWORD': '', 'EMAIL_USE_SSL': 'false', 'EMAIL_USE_TLS': 'false',
           'ACCOUNTS_SERVICE_KEY': 'browser-test-only', 'PAYMENTS_SERVICE_KEY': 'browser-test-only',
           'PAYMENT_PROVIDER': 'mock', 'PYTHONUNBUFFERED': '1',
           **{name.upper()+'_URL': url for name, url in urls.items()},
           **{name.upper()+'_BROWSER_URL': url for name, url in urls.items()}}
    mailbox = Mailbox()
    smtp = Controller(mailbox, hostname='127.0.0.1', port=ports['smtp'])
    smtp.start()
    try:
        for name in CORE_SERVICES:
            folder = Path(temporary)/name
            shutil.copytree(ROOT/'services'/name, folder, ignore=shutil.ignore_patterns('*.sqlite3', '__pycache__', 'staticfiles'))
            folders[name] = folder
            subprocess.run([sys.executable, 'manage.py', 'migrate', '--noinput'], cwd=folder, env=env, check=True, capture_output=True)
        subprocess.run([sys.executable, 'manage.py', 'shell', '-c',
            "from django.contrib.auth import get_user_model; get_user_model().objects.create_superuser(email='admin@example.test',password='Demo!AdminPass923')"],
            cwd=folders['accounts'], env=env, check=True, capture_output=True)
        for name in SERVICES:
            log = open(Path(temporary)/(name+'.log'), 'w+')
            logs.append((name, log))
            if name == 'accounts' or name in WORKSPACE_SERVICES:
                run_env = {**env, 'FITPASS_COMPONENT': name}
                folder = folders['accounts']
            else:
                run_env = env
                folder = folders[name]
            processes.append(subprocess.Popen([sys.executable, 'manage.py', 'runserver', f'127.0.0.1:{ports[name]}', '--noreload'],
                cwd=folder, env=run_env, stdout=log, stderr=log))
        member = browser()
        for _ in range(100):
            try:
                status, _, _ = visit(member, urls['accounts']+'/signup/')
                if status == 200:
                    break
            except URLError:
                pass
            time.sleep(.1)
        def expect(state, service, path, data=None, status=200):
            result = visit(state, urls[service]+path, data)
            assert result[0] == status, (service, path, result[0], result[1][-600:])
            return result
        _, application_form, signup_destination = expect(member,'accounts','/signup/', {'email':'member@example.test','first_name':'Demo','last_name':'Member',
            'password1':'Demo!MemberPass923','password2':'Demo!MemberPass923'})
        assert signup_destination == urls["registration"] + "/registration/apply/"
        assert "Submit application" in application_form
        _, status_page, _ = expect(member, 'approval', '/approval/card/')
        assert "No application submitted" in status_page
        expect(member,'payments','/payments/')
        import uuid
        expect(member,'payments','/payments/orders/', {'purpose':'initial','request_id':str(uuid.uuid4())},status=409)
        _, html, _ = expect(member,'registration','/registration/apply/',
            {'full_name':'Demo Member','phone':'0900000000','plan':'monthly'},status=201)
        application = re.search(r'Application reference: ([0-9a-f-]{36})',html).group(1)
        _, status_page, _ = expect(member, 'approval', '/approval/card/')
        assert "Awaiting admin review" in status_page
        admin = browser()
        expect(admin,'accounts','/login/')
        expect(admin,'accounts','/login/',{'username':'admin@example.test','password':'Demo!AdminPass923'})
        expect(admin,'approval','/approval/')
        _, dashboard, _ = expect(admin,'approval','/approval/applications/review/',
            {'application_id':application,'decision':'approve','ui':'1'})
        _, application_status, _ = expect(member, 'registration', '/registration/apply/')
        assert "Go to payments" in application_status
        membership = re.search(r'/approval/memberships/([0-9a-f-]{36})/actions/',dashboard).group(1)
        expect(member,'payments','/payments/')
        _, _, order_url = expect(member,'payments','/payments/orders/',{'purpose':'initial','request_id':str(uuid.uuid4())})
        payment = re.search(r'/orders/([0-9a-f-]{36})/',order_url).group(1)
        expect(member,'payments',f'/payments/orders/{payment}/mock-complete/',{})
        expect(admin,'approval','/approval/')
        expect(admin,'approval',f'/approval/memberships/{membership}/actions/',{'action':'activate','payment_id':payment,'ui':'1'})
        _, card, _ = expect(member,'approval','/approval/card/')
        assert 'Membership is valid.' in card
        _, attendance, _ = expect(member, 'attendance', '/workspace/attendance/')
        assert 'Download QR code' in attendance
        _, qr, _ = expect(member, 'approval', '/approval/card/qr.svg')
        assert '<svg' in qr
        # The QR holds only this token, so read it from Approval instead of decoding the image.
        code = subprocess.run([sys.executable, 'manage.py', 'shell', '-v', '0', '-c',
            "from approval.models import Membership; print(Membership.objects.get().qr_token)"],
            cwd=folders['approval'], env=env, check=True, capture_output=True, text=True).stdout.strip()
        expect(admin, 'attendance', '/workspace/attendance/')
        expect(admin, 'attendance', '/workspace/attendance/', {'membership_code': str(uuid.uuid4())}, status=400)
        _, scanned, _ = expect(admin, 'attendance', '/workspace/attendance/', {'membership_code': code})
        assert 'Demo Member is checked in.' in scanned
        _, scanned, _ = expect(admin, 'attendance', '/workspace/attendance/', {'membership_code': code})
        assert 'Demo Member is already checked in' in scanned
        assert expect(member, 'attendance', '/workspace/attendance/occupancy/')[1] == '{"occupancy": 1}'
        _, attendance, _ = expect(member, 'attendance', '/workspace/attendance/')
        checkout_path = re.search(r'action="(/workspace/attendance/checkout/\d+/)"', attendance).group(1)
        _, attendance, _ = expect(member, 'attendance', checkout_path, {})
        assert 'checked out' in attendance
        assert expect(member, 'attendance', '/workspace/attendance/occupancy/')[1] == '{"occupancy": 0}'
        _, report, report_url = expect(admin, 'reports', '/workspace/reports/')
        assert report_url.startswith(urls['reports'])
        assert 'Gym usage heat map' in report
        _, issue_page, issue_url = expect(member, 'issues', '/workspace/issues/', {
            'category': 'recommendation', 'subject': 'Open earlier', 'description': 'Earlier opening would help.',
        })
        assert issue_url.startswith(urls['issues'])
        assert 'Open earlier' in issue_page
        expect(admin, 'accounts', '/workspace/reports/', status=404)
        expect(member, 'accounts', '/workspace/issues/', {'subject': 'Wrong origin'}, status=404)
        def process_notifications(*args):
            subprocess.run([sys.executable, 'manage.py', 'process_notifications', *args],
                           cwd=folders['accounts'], env=env, check=True)

        # An offline worker can drain both durable feeds and safely poll again.
        process_notifications()
        process_notifications()
        inbox = '/workspace/notifications/'
        _, admin_page, _ = expect(admin, 'accounts', inbox)
        assert 'Demo Member applied for a monthly subscription' in admin_page
        assert admin_page.count('Application approved') == 1
        assert 'Membership activated' not in admin_page
        admin_notice_url = re.search(
            r'action="(/workspace/notifications/\d+/)"[^>]*>(?:(?!</form>).)*?applied for a monthly subscription',
            admin_page, re.DOTALL,
        ).group(1)
        assert 'New report: Open earlier' in admin_page
        assert '3 unread' in admin_page
        _, admin_notice, _ = expect(admin, 'accounts', admin_notice_url, {})
        assert application in admin_notice and urls['approval'] + '/approval/' in admin_notice
        decision_url = re.search(
            r'action="(/workspace/notifications/\d+/)"[^>]*>(?:(?!</form>).)*?Application approved',
            admin_page, re.DOTALL,
        ).group(1)
        expect(member, 'accounts', decision_url, {}, status=404)
        _, decision, _ = expect(admin, 'accounts', decision_url, {})
        assert 'Demo Member' in decision and 'Monthly plan' in decision
        assert f'Application {application} was approved.' in decision
        assert 'Manage members' in decision and urls['approval'] + '/approval/' in decision
        _, member_page, _ = expect(member, 'accounts', inbox)
        assert 'Membership activated' in member_page and 'Application approved' in member_page
        assert 'Application submitted' not in member_page
        member_notice_url = re.search(r'action="(/workspace/notifications/\d+/)"', member_page).group(1)
        _, member_notice, _ = expect(member, 'accounts', member_notice_url, {})
        assert '1 unread' in member_notice
        assert 'View membership' in member_notice
        assert 'Mark as read' not in expect(member, 'accounts', inbox)[1]
        assert '1 unread' in expect(admin, 'accounts', inbox)[1]
        assert sorted((m['To'], m['Subject']) for m in mailbox.messages) == [
            ('admin@example.test', 'Application approved'),
            ('admin@example.test', 'Demo Member applied for a monthly subscription'),
            ('member@example.test', 'Application approved'),
            ('member@example.test', 'Membership activated'),
        ]
        for message in mailbox.messages:
            if message['To'] == 'admin@example.test':
                assert application in message.get_content()
                assert urls['approval'] + '/approval/' in message.get_content()
        print('PASS: private inboxes, admin decision alerts, four SMTP deliveries and no duplicates on replay')
        # Move the isolated test membership to the reminder date in its owning service.
        subprocess.run([sys.executable, 'manage.py', 'shell', '-c',
                        'from datetime import timedelta; from django.utils import timezone; '
                        'from approval.models import Membership; '
                        'Membership.objects.update(expires_on=timezone.localdate()+timedelta(days=7))'],
                       cwd=folders['approval'], env=env, check=True, capture_output=True)
        mailbox.available = False
        process_notifications()
        reminder = 'Membership expires in 7 days'
        assert expect(member, 'accounts', inbox)[1].count(reminder) == 1
        assert len(mailbox.messages) == 4
        mailbox.available = True
        process_notifications('--email-only', '--retry-failed')
        process_notifications()
        assert len(mailbox.messages) == 5
        assert mailbox.messages[-1]['To'] == 'member@example.test'
        assert mailbox.messages[-1]['Subject'] == reminder
        assert expect(member, 'accounts', inbox)[1].count(reminder) == 1
        print('PASS: SMTP failure preserved the reminder, email-only retry delivered it once')
        expect(member,'registration','/registration/apply/')
        expect(member,'accounts','/')
        expired_cookie = next(cookie for cookie in member[1] if cookie.name == "sessionid")
        _, payments_page, _ = expect(member, 'payments', '/payments/')
        assert f'href="{urls["accounts"]}/sign-out/"' in payments_page
        _, confirmation, _ = expect(member, 'accounts', '/sign-out/')
        assert 'action="/logout/"' in confirmation
        expect(member, 'accounts', '/api/v1/auth/me/')
        expect(member, 'accounts', '/logout/', {})
        replay = browser()
        replay[1].set_cookie(expired_cookie)
        expect(replay, 'accounts', '/api/v1/auth/me/', status=401)
        for service, path in (('registration', '/registration/apply/'), ('approval', '/approval/card/'), ('payments', '/payments/')):
            # A replayed cookie cannot authenticate on any component.
            _, html, final_url = expect(replay, service, path)
            assert final_url.startswith(urls['accounts'] + '/login/?next='), (service, final_url)
            assert 'Sign in' in html
            replay[1].set_cookie(expired_cookie)
        print('PASS: real HTTP signup -> application -> approval -> mock payment -> activation -> membership -> check-in -> checkout; cookies and CSRF preserved; logout revokes access across services')
    except Exception:
        for name, log in logs:
            log.flush(); log.seek(0)
            print(name+':\n'+log.read()[-5000:], file=sys.stderr)
        raise
    finally:
        smtp.stop()
        for process in processes:
            process.terminate()
        for process in processes:
            process.wait(timeout=10)
        for _, log in logs:
            log.close()
