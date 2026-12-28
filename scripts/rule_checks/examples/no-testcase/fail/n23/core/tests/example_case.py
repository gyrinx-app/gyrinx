import django.test
from django import test as django_test
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import TestCase, testcases
from django.test import TransactionTestCase as TxnTestCase


class CaseFromImport(TestCase):
    def test_one(self):
        pass


class CaseFromAlias(TxnTestCase):
    def test_two(self):
        pass


class CaseFromModule(django.test.SimpleTestCase):
    def test_three(self):
        pass


class CaseFromTestcases(testcases.LiveServerTestCase):
    def test_four(self):
        pass


class CaseFromPackageImport(django_test.TestCase):
    def test_six(self):
        pass


class CaseFromStaticLive(StaticLiveServerTestCase):
    def test_seven(self):
        pass
