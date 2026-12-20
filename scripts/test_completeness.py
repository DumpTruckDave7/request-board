"""Offline failure tests. All provider calls are mocked; no credentials needed."""
import datetime
import json
import unittest
from unittest.mock import patch
import pull_work_orders as wo
import pull_mail as mail
import pull_teams as teams
import pull_calls as calls
import pull_appfolio_reports as reports
import pull_column as column
import clerkchat_history as history
import sync_contacts as contacts

class FeedCompleteness(unittest.TestCase):
    def setUp(self):
        self.events = []
        def upload(data, name):
            self.events.append((name, json.loads(data)))
            return 201
        self.patches = [patch.object(wo, "upload", side_effect=upload),
                        patch.object(wo,"graph_token",return_value="TEST"),
                        patch.object(wo,"env",return_value="fake")]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
    def test_status_only_after_confirmed_data(self):
        with patch.object(wo,"appfolio_rows",return_value=(200,[{"work_order_id":1}],1)):
            wo.main()
        self.assertEqual([n for n,_ in self.events],["work_orders.json","wo_ids.json","work_orders_status.json"])
        self.assertTrue(self.events[-1][1]["complete"])
    def test_unconfirmed_upload_stops(self):
        with patch.object(wo,"upload",return_value=202):
            with self.assertRaises(RuntimeError):
                wo.checked_upload({}, "test.json")
    def test_failed_status_has_no_fresh_timestamp(self):
        wo.write_status("test_status.json",False,fetched_at="today")
        self.assertFalse(self.events[-1][1]["complete"])
        self.assertNotIn("fetched_at", self.events[-1][1])
    def test_work_order_malformed_page(self):
        with patch.object(wo,"call",return_value=(200,b'{}')):
            with self.assertRaises(ValueError):
                wo.appfolio_rows()
        self.assertFalse(self.events)
    def test_work_order_repeated_page(self):
        page={"results":[{"id":1}],"next_page_url":"https://fake.appfolio.com/page"}
        with patch.object(wo,"call",return_value=(200,json.dumps(page).encode())):
            with self.assertRaises(ValueError):
                wo.appfolio_rows()
        self.assertFalse(self.events)
    def test_mail_failure_retains_complete(self):
        with patch.object(mail,"MAILBOXES",["test@example.test"]),patch.object(mail,"get",side_effect=[(200,{"value":[{"id":1}],"@odata.nextLink":"https://graph.microsoft.com/page"}),(500,None),(200,{"value":[]})]):
            with self.assertRaises(SystemExit): mail.main()
        self.assertEqual([n for n,_ in self.events],["mail_status.json"])
        self.assertFalse(self.events[-1][1]["complete"])
    def test_mail_success_follows_pages(self):
        with patch.object(mail,"MAILBOXES",["test@example.test"]),patch.object(mail,"FOLDERS",["inbox"]),patch.object(mail,"get",side_effect=[(200,{"value":[{"id":1}],"@odata.nextLink":"https://graph.microsoft.com/page"}),(200,{"value":[{"id":2}]})]):
            mail.main()
        self.assertEqual([n for n,_ in self.events],["Private/mail.json","mail_status.json"])
        self.assertEqual(self.events[0][1]["row_count"],2)
    def test_teams_partial_preserves_failed_person(self):
        with patch.object(teams,"STAFF",["one@test.example","two@test.example"]),patch.object(teams,"pull_user",side_effect=[("ok",1,[{"id":"1"}]),("failed",0,[])]):
            with self.assertRaises(SystemExit): teams.main()
        self.assertEqual([n for n,_ in self.events],["Private/Teams/teams_cloud_one.json","teams_status.json"])
        self.assertFalse(self.events[-1][1]["people"]["two"]["complete"])
    def test_teams_bad_nextlink(self):
        with patch.object(teams,"get",return_value=(200,{"value":[],"@odata.nextLink":"https://untrusted.example/page"})):
            status,_,_=teams.pull_user("test@example.test","test",datetime.datetime.now(datetime.timezone.utc),"2026-01-01")
        self.assertNotEqual(status,"ok")
    def test_calls_partial_preserves_complete(self):
        with patch.object(calls,"get",side_effect=[(200,{"value":[]}), (500,{})]):
            with self.assertRaises(SystemExit): calls.main()
        self.assertEqual([n for n,_ in self.events],["calls_status.json"])
        self.assertFalse(self.events[-1][1]["complete"])
    def test_reports_individual_success_only(self):
        with patch.object(reports,"REPORTS",{"one":{},"two":{}}),patch.object(reports,"fetch",side_effect=[(200,[{"id":1}]),("pagination incomplete",None)]):
            with self.assertRaises(SystemExit): reports.main()
        self.assertEqual([n for n,_ in self.events],["one.json","reports_index.json"])
        self.assertFalse(self.events[-1][1]["reports"]["two"]["complete"])
    def test_column_missing_has_more_fails(self):
        with patch.object(column,"get",return_value=(200,{"items":[]})):
            with self.assertRaises(ValueError): column.list_all("test",{},"TEST")
    def test_column_repeated_cursor_fails(self):
        with patch.object(column,"get",return_value=(200,{"items":[{"id":"same"}],"has_more":True})):
            with self.assertRaises(ValueError): column.list_all("test",{},"TEST")
    def test_clerkchat_checkpoint_separate(self):
        history.save({"1":{"id":"1"}},"checkpoint")
        self.assertEqual(self.events[0][0],"clerkchat_history_partial.json")
        self.assertFalse(self.events[-1][1]["complete"])
    def test_incomplete_contact_source_fails(self):
        for doc in [None,{},{"results":[],"complete":False}]:
            with self.assertRaises(ValueError): contacts.rows(doc)
        self.assertEqual(contacts.rows({"results":[],"complete":True}),[])

if __name__ == "__main__":
    unittest.main(verbosity=2)
