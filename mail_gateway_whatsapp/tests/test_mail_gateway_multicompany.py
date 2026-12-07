# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user, tagged

from odoo.addons.mail.tools.discuss import Store


@tagged("-at_install", "post_install")
class TestMailGatewayMulticompany(TransactionCase):
    """A user whose active company is not the gateway's can still load the
    messaging data (/mail/data) of the records he can read: the gateway's
    multicompany rule must not turn into an access error."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_gw = cls.env["res.company"].create({"name": "Gateway company"})
        cls.company_other = cls.env["res.company"].create({"name": "Other company"})
        cls.gateway = cls.env["mail.gateway"].create(
            {
                "name": "WhatsApp gateway",
                "gateway_type": "whatsapp",
                "token": "token-multicompany",
                "whatsapp_security_key": "key-multicompany",
                "webhook_secret": "secret-multicompany",
                "company_id": cls.company_gw.id,
            }
        )
        cls.channel = cls.env["discuss.channel"].create(
            {
                "name": "Customer chat",
                "channel_type": "gateway",
                "gateway_id": cls.gateway.id,
                "gateway_channel_token": "34600000001",
                "company_id": cls.company_gw.id,
            }
        )
        companies = [(6, 0, (cls.company_gw | cls.company_other).ids)]
        cls.admin = new_test_user(
            cls.env,
            login="gw_mc_admin",
            groups="base.group_user,base.group_system,mail_gateway.gateway_user",
            company_id=cls.company_other.id,
            company_ids=companies,
        )
        cls.user = new_test_user(
            cls.env,
            login="gw_mc_user",
            groups="base.group_user,mail_gateway.gateway_user",
            company_id=cls.company_other.id,
            company_ids=companies,
        )

    def _env(self, user):
        self.env.invalidate_all()
        return self.env(
            user=user,
            context=dict(self.env.context, allowed_company_ids=self.company_other.ids),
        )

    def test_gateway_is_hidden_with_other_company(self):
        with self.assertRaises(AccessError):
            self._env(self.admin)["mail.gateway"].browse(self.gateway.id).name

    def test_channel_to_store_with_other_company(self):
        env = self._env(self.admin)
        channel = env["discuss.channel"].search([("id", "=", self.channel.id)])
        self.assertEqual(channel, self.channel)
        store = Store()
        store.add(channel)
        data = {c["id"]: c for c in store.get_result()["discuss.channel"]}
        self.assertEqual(
            data[self.channel.id]["gateway"],
            {"id": self.gateway.id, "name": "WhatsApp gateway", "type": "whatsapp"},
        )
        self.assertEqual(data[self.channel.id]["gateway_name"], "WhatsApp gateway")

    def test_notification_to_store_with_other_company(self):
        message = self.env["mail.message"].create(
            {
                "model": "res.partner",
                "res_id": self.user.partner_id.id,
                "body": "Hello",
                "message_type": "comment",
                "author_id": self.user.partner_id.id,
            }
        )
        notification = self.env["mail.notification"].create(
            {
                "mail_message_id": message.id,
                "res_partner_id": self.user.partner_id.id,
                "gateway_channel_id": self.channel.id,
                "notification_type": "gateway",
                "gateway_type": "whatsapp",
            }
        )
        env = self._env(self.user)
        with self.assertRaises(AccessError):
            env["discuss.channel"].browse(self.channel.id).name
        self.env.invalidate_all()
        store = Store()
        env["mail.notification"].browse(notification.id)._to_store(store, [])
        data = {n["id"]: n for n in store.get_result()["mail.notification"]}
        self.assertEqual(data[notification.id]["channel_name"], "Customer chat")
