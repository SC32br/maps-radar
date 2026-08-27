"""Tests for collectors: parsing logic, no network calls."""

import pytest

from app.collectors.twogis import (
    extract_contacts,
    extract_firm_from_state,
    extract_schedule,
    parse_initial_state,
)
from app.collectors.yandex import YandexMapsCollector
from app.collectors.google import extract_google_item, parse_google_maps_response
from app.enrich import _extract_emails, _is_false_positive_email


class TestTwoGisContactGroups:
    """Test 2GIS contact_groups extraction from initialState."""

    def test_extract_phone(self):
        contact_groups = [
            {
                "contacts": [
                    {"type": "phone", "text": "+7 4832 123456"},
                    {"type": "phone", "text": "+7 900 1234567"},
                ]
            }
        ]
        result = extract_contacts(contact_groups)
        assert result["phone"] == "+7 4832 123456"
        assert result["phones"] == ["+7 4832 123456", "+7 900 1234567"]

    def test_extract_website(self):
        contact_groups = [
            {
                "contacts": [
                    {"type": "website", "text": "https://example.ru"},
                ]
            }
        ]
        result = extract_contacts(contact_groups)
        assert result["website"] == "https://example.ru"

    def test_extract_email(self):
        contact_groups = [
            {
                "contacts": [
                    {"type": "email", "text": "info@example.ru"},
                    {"type": "email", "text": "sales@example.ru"},
                ]
            }
        ]
        result = extract_contacts(contact_groups)
        assert result["email"] == "info@example.ru"
        assert result["emails"] == ["info@example.ru", "sales@example.ru"]

    def test_extract_socials(self):
        contact_groups = [
            {
                "contacts": [
                    {"type": "vkontakte", "text": "https://vk.com/test"},
                    {"type": "telegram", "text": "https://t.me/test"},
                    {"type": "instagram", "text": "https://instagram.com/test"},
                ]
            }
        ]
        result = extract_contacts(contact_groups)
        assert result["socials"]["vkontakte"] == "https://vk.com/test"
        assert result["socials"]["telegram"] == "https://t.me/test"
        assert result["socials"]["instagram"] == "https://instagram.com/test"

    def test_extract_whatsapp(self):
        contact_groups = [
            {
                "contacts": [
                    {"type": "whatsapp", "text": "+79001234567"},
                ]
            }
        ]
        result = extract_contacts(contact_groups)
        assert result["whatsapp"] == "+79001234567"

    def test_empty_contact_groups(self):
        result = extract_contacts([])
        assert result["phone"] == ""
        assert result["phones"] == []
        assert result["website"] == ""

    def test_mixed_contact_groups(self):
        contact_groups = [
            {
                "contacts": [
                    {"type": "phone", "text": "+7 900 111 22 33"},
                    {"type": "website", "text": "https://firm.ru"},
                ]
            },
            {
                "contacts": [
                    {"type": "email", "text": "mail@firm.ru"},
                ]
            },
        ]
        result = extract_contacts(contact_groups)
        assert result["phone"] == "+7 900 111 22 33"
        assert result["website"] == "https://firm.ru"
        assert result["email"] == "mail@firm.ru"


class TestTwoGisInitialStateParsing:
    """Test 2GIS initialState JSON parsing."""

    def test_parse_initial_state_basic(self):
        html = '''
        <html>
        <script>
        var initialState = JSON.parse('{"data":{"entity":{"profile":{"123":{"data":{"id":"123","name":"Test Firm"}}}}}}');
        </script>
        </html>
        '''
        state = parse_initial_state(html)
        assert state is not None
        assert state["data"]["entity"]["profile"]["123"]["data"]["name"] == "Test Firm"

    def test_parse_initial_state_with_escapes(self):
        html = '''
        <script>
        var initialState = JSON.parse('{"data":{"name":"Test Firm","address":"Street 1"}}');
        </script>
        '''
        state = parse_initial_state(html)
        assert state is not None
        assert state["data"]["name"] == "Test Firm"
        assert state["data"]["address"] == "Street 1"

    def test_parse_initial_state_not_found(self):
        html = "<html><body>No state here</body></html>"
        state = parse_initial_state(html)
        assert state is None

    def test_extract_schedule(self):
        schedule = {
            "Mon": {"working_hours": [{"from": "09:00", "to": "18:00"}]},
            "Tue": {"working_hours": [{"from": "09:00", "to": "18:00"}]},
        }
        hours = extract_schedule(schedule)
        assert "Mon: 09:00-18:00" in hours
        assert "Tue: 09:00-18:00" in hours


class TestYandexJsonExtract:
    """Test Yandex Maps JSON array extraction."""

    def test_extract_items_array(self):
        collector = YandexMapsCollector()
        html_snippet = '''
        <script>
        {"requestQuery":"test query","something":true,"items":[
            {"id":"123","title":"Firm One","address":{"fullAddress":"Street 1"}},
            {"id":"456","title":"Firm Two","address":{"fullAddress":"Street 2"}}
        ],"totalResultCount":2}
        </script>
        '''
        items = collector._extract_items_json(html_snippet)
        assert len(items) == 2
        assert items[0]["id"] == "123"
        assert items[0]["title"] == "Firm One"
        assert items[1]["id"] == "456"

    def test_extract_nested_brackets(self):
        collector = YandexMapsCollector()
        html_snippet = '''
        {"requestQuery":"q","items":[
            {"id":"1","phones":["+7900","[ignored]"],"nested":{"arr":[1,2,3]}}
        ]}
        '''
        items = collector._extract_items_json(html_snippet)
        assert len(items) == 1
        assert items[0]["id"] == "1"
        assert items[0]["phones"] == ["+7900", "[ignored]"]

    def test_extract_with_strings_containing_brackets(self):
        collector = YandexMapsCollector()
        html_snippet = '''
        {"requestQuery":"q","items":[
            {"id":"1","name":"Test [Company]","desc":"Has ] and [ chars"}
        ]}
        '''
        items = collector._extract_items_json(html_snippet)
        assert len(items) == 1
        assert items[0]["name"] == "Test [Company]"

    def test_missing_anchor(self):
        collector = YandexMapsCollector()
        html_snippet = '<html><body>No JSON here</body></html>'
        items = collector._extract_items_json(html_snippet)
        assert items == []

    def test_missing_items_after_anchor(self):
        collector = YandexMapsCollector()
        html_snippet = '{"requestQuery":"q","noItemsHere":true}'
        items = collector._extract_items_json(html_snippet)
        assert items == []


class TestGoogleMapsParser:
    """Test Google Maps tbm=map response parsing."""

    def test_parse_response_with_prefix(self):
        response = ''')]}'
        {"d":"[[null,[[null,[\\"item1\\"],[\\"item2\\"]]]]"}'''
        result = parse_google_maps_response(response)
        assert isinstance(result, list)

    def test_parse_empty_response(self):
        result = parse_google_maps_response("")
        assert result == []

    def test_parse_invalid_json(self):
        result = parse_google_maps_response("not json at all")
        assert result == []

    def test_extract_google_item_basic(self):
        item = [None] * 15
        item[14] = [None] * 200
        item[14][11] = "Test Business"
        item[14][39] = "123 Test Street"
        item[14][78] = "place_abc123"

        item[14][9] = [None, None, 55.7558, 37.6173]

        item[14][4] = [None, None, None, None, None, None, None, 4.5, 100]

        item[14][7] = ["https://example.com"]

        item[14][178] = [[None, None, None, "+1234567890"]]

        result = extract_google_item(item)
        assert result is not None
        assert result["title"] == "Test Business"
        assert result["address"] == "123 Test Street"
        assert result["place_id"] == "place_abc123"
        assert result["latitude"] == 55.7558
        assert result["longitude"] == 37.6173
        assert result["rating"] == 4.5
        assert result["review_count"] == 100
        assert result["website"] == "https://example.com"
        assert result["phone"] == "+1234567890"

    def test_extract_google_item_missing_data(self):
        result = extract_google_item(None)
        assert result is None

        result = extract_google_item([])
        assert result is None

    def test_extract_google_item_no_title(self):
        item = [None] * 15
        item[14] = [None] * 20
        result = extract_google_item(item)
        assert result is None


class TestEmailRegex:
    """Test email extraction with false positive filtering."""

    def test_extract_valid_emails(self):
        text = "Contact us at info@company.ru or sales@firm.com"
        emails = _extract_emails(text)
        assert "info@company.ru" in emails
        assert "sales@firm.com" in emails

    def test_skip_example_domain(self):
        text = "Email: test@example.com and real@firm.ru"
        emails = _extract_emails(text)
        assert "test@example.com" not in emails
        assert "real@firm.ru" in emails

    def test_skip_noreply(self):
        text = "From noreply@service.ru, contact support@firm.ru"
        emails = _extract_emails(text)
        assert "noreply@service.ru" not in emails
        assert "support@firm.ru" in emails

    def test_skip_wix_sentry(self):
        text = "support@wix.com and error@sentry.io and real@firm.ru"
        emails = _extract_emails(text)
        assert "support@wix.com" not in emails
        assert "error@sentry.io" not in emails
        assert "real@firm.ru" in emails

    def test_dedupe_emails(self):
        text = "info@firm.ru info@firm.ru INFO@FIRM.RU"
        emails = _extract_emails(text)
        assert len(emails) == 1

    def test_false_positive_check(self):
        assert _is_false_positive_email("test@example.com")
        assert _is_false_positive_email("noreply@service.ru")
        assert _is_false_positive_email("info@example.ru")
        assert not _is_false_positive_email("info@realfirm.ru")
        assert not _is_false_positive_email("contact@company.com")
