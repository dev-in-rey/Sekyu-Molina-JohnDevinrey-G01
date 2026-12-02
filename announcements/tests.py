from django.contrib import admin
from django.db import IntegrityError, connection, transaction
from django.db.models.deletion import ProtectedError
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import CustomUser
from announcements.admin import AnnouncementAdmin
from announcements.apps import AnnouncementsConfig
from announcements.forms import AnnouncementForm
from announcements.models import Announcement


class AnnouncementModelFormAndViewsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_user(
            username="ann_admin",
            email="ann.admin@sekyu.ph",
            password="SecurePassword123!",
            first_name="John",
            last_name="Molina",
            role=CustomUser.Role.ADMIN,
        )
        self.resident = CustomUser.objects.create_user(
            username="ann_resident",
            email="ann.res@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.RESIDENT,
            is_approved=True,
        )
        self.guard = CustomUser.objects.create_user(
            username="ann_guard",
            email="ann.guard@sekyu.ph",
            password="SecurePassword123!",
            role=CustomUser.Role.GUARD,
        )
        self.notice = Announcement.objects.create(
            admin_user=self.admin,
            title="  Gatehouse   Maintenance  ",
            content="  Main gate lane 1 will undergo resurfacing on Saturday 8AM.  ",
            priority_level=Announcement.PriorityLevel.URGENT,
        )

    def test_model_config_admin_constraints_and_protect(self):
        self.assertEqual(AnnouncementsConfig.name, "announcements")
        self.assertIn(Announcement, admin.site._registry)
        self.assertIsInstance(admin.site._registry[Announcement], AnnouncementAdmin)
        self.assertEqual(self.notice.title, "Gatehouse Maintenance")
        self.assertIn("[URGENT] Gatehouse Maintenance", str(self.notice))

        # ON DELETE RESTRICT (PROTECT) on admin_user
        with self.assertRaises(ProtectedError):
            self.admin.delete()

        # Invalid priority_level violates CheckConstraint
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO announcements (
                            admin_user_id, title, content, priority_level, created_at
                        ) VALUES (%s, 'Bad', 'Some valid body text', 'CRITICAL', CURRENT_TIMESTAMP)
                        """,
                        [self.admin.pk],
                    )

    def test_announcement_form_validation(self):
        # Pre-existing form-select class branch
        form = AnnouncementForm()
        form.fields["priority_level"].widget.attrs["class"] = "form-select"
        form.__init__()

        bad = AnnouncementForm(
            data={"title": "Hi", "priority_level": "NORMAL", "content": "Short"}
        )
        self.assertFalse(bad.is_valid())
        self.assertIn("title", bad.errors)
        self.assertIn("content", bad.errors)

        bad.cleaned_data = {"title": "  a ", "content": "  short "}
        with self.assertRaises(Exception):
            bad.clean_title()
        with self.assertRaises(Exception):
            bad.clean_content()

    def test_rbac_feed_filtering_and_admin_crud(self):
        list_url = reverse("announcement_list")
        create_url = reverse("announcement_create")
        edit_url = reverse("announcement_edit", kwargs={"pk": self.notice.pk})
        del_url = reverse("announcement_delete", kwargs={"pk": self.notice.pk})

        # Anonymous redirected
        for url in (list_url, create_url, edit_url, del_url):
            self.assertEqual(self.client.get(url).status_code, 302)

        # Resident & Guard can read feed, blocked (403) from create/edit/delete
        for viewer in (self.resident, self.guard):
            self.client.force_login(viewer)
            resp = self.client.get(list_url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, "Gatehouse Maintenance")
            self.assertEqual(self.client.get(create_url).status_code, 403)
            self.assertEqual(self.client.get(edit_url).status_code, 403)
            self.assertEqual(self.client.get(del_url).status_code, 403)

        # Admin CRUD lifecycle + all priority badge branches
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(create_url).status_code, 200)
        self.assertEqual(
            self.client.post(create_url, {"title": "X", "content": "short", "priority_level": "HIGH"}).status_code,
            200,
        )

        for prio, title in (
            (Announcement.PriorityLevel.HIGH, "Curfew Reminder"),
            (Announcement.PriorityLevel.NORMAL, "Garbage Collection"),
            (Announcement.PriorityLevel.LOW, "Clubhouse Yoga"),
        ):
            ok_create = self.client.post(
                create_url,
                {
                    "title": title,
                    "priority_level": prio,
                    "content": "Detailed subdivision community announcement body text for residents.",
                },
                follow=True,
            )
            self.assertRedirects(ok_create, list_url)

        # Query efficiency & filtering
        with self.assertNumQueries(4):
            feed = self.client.get(list_url)
        self.assertEqual(feed.status_code, 200)
        self.assertContains(feed, "HIGH PRIORITY")

        filtered = self.client.get(list_url + "?priority=URGENT&q=Gatehouse")
        self.assertContains(filtered, "Gatehouse Maintenance")
        self.assertNotContains(filtered, "Clubhouse Yoga")

        # Edit (invalid + valid)
        self.assertEqual(self.client.get(edit_url).status_code, 200)
        self.assertEqual(
            self.client.post(edit_url, {"title": "A", "content": "B", "priority_level": "NORMAL"}).status_code,
            200,
        )
        ok_edit = self.client.post(
            edit_url,
            {
                "title": "Updated Gatehouse Maintenance",
                "priority_level": Announcement.PriorityLevel.HIGH,
                "content": "Updated resurfacing schedule moved to Sunday at 9:00 AM.",
            },
            follow=True,
        )
        self.assertRedirects(ok_edit, list_url)
        self.notice.refresh_from_db()
        self.assertEqual(self.notice.title, "Updated Gatehouse Maintenance")

        # Delete confirm GET + POST delete + empty state
        self.assertEqual(self.client.get(del_url).status_code, 200)
        del_resp = self.client.post(del_url, follow=True)
        self.assertRedirects(del_resp, list_url)
        self.assertFalse(Announcement.objects.filter(pk=self.notice.pk).exists())

        Announcement.objects.all().delete()
        empty_resp = self.client.get(list_url)
        self.assertContains(empty_resp, "No community announcements yet")
