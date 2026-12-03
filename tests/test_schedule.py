import importlib.util
from pathlib import Path
from datetime import datetime
import unittest

spec=importlib.util.spec_from_file_location('schedule',Path(__file__).parents[1]/'custom_components/mosobleirc/schedule.py')
s=importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)
class TestSchedule(unittest.TestCase):
    def at(self,h,m=0): return datetime(2026,12,3,h,m,tzinfo=s.MOSCOW)
    def test_hours(self):
        for h,m,expected in [(5,59,False),(6,0,True),(22,59,True),(23,0,False)]:
            self.assertEqual(s.is_open(self.at(h,m)),expected)
    def test_night(self):
        self.assertEqual(s.next_poll(self.at(1)),self.at(6))
        self.assertEqual(s.next_poll(self.at(23)).day,4)
        self.assertEqual(s.next_poll(self.at(23)).hour,6)
    def test_close(self):
        self.assertEqual(s.next_poll(self.at(22)),self.at(23))
    def test_retry(self):
        self.assertEqual(s.next_poll(self.at(12),15),self.at(12,15))
