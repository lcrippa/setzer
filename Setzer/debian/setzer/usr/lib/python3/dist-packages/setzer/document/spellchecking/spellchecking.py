#!/usr/bin/env python3
# coding: utf-8

# Copyright (C) 2017-present Robert Griesel
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# 
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
# 
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk

try:
    gi.require_version('Spelling', '1')
    from gi.repository import Spelling
except (ValueError, ImportError):
    Spelling = None

from setzer.app.service_locator import ServiceLocator


def is_available():
    return Spelling != None

def get_languages():
    ''' Return a list of (code, name) tuples for all available dictionaries. '''

    if Spelling == None: return []
    provider = Spelling.Provider.get_default()
    if provider == None: return []

    languages = provider.list_languages()
    if hasattr(languages, 'get_n_items'):
        languages = [languages.get_item(i) for i in range(languages.get_n_items())]
    result = [(language.get_code(), language.get_name()) for language in languages]
    return sorted(result, key=lambda language: language[1])


class Spellchecking(object):
    ''' Spellchecking for LaTeX documents (libspelling), optional dependency. '''

    def __init__(self, document):
        self.document = document
        self.settings = ServiceLocator.get_settings()
        self.adapter = None
        self.word = None

        if Spelling == None or not document.is_latex_document(): return

        self.set_language(self.settings.get_value('preferences', 'spelling_language'))
        self.adapter = Spelling.TextBufferAdapter.new(document.source_buffer, Spelling.Checker.get_default())
        self.adapter.set_enabled(self.settings.get_value('preferences', 'enable_spellchecking'))

        self.settings.connect('settings_changed', self.on_settings_changed)

    def close(self):
        if self.adapter != None:
            self.adapter.set_enabled(False)
            self.adapter = None

    def on_settings_changed(self, settings, parameter):
        section, item, value = parameter

        if self.adapter == None: return
        if (section, item) == ('preferences', 'enable_spellchecking'):
            self.adapter.set_enabled(value)
        if (section, item) == ('preferences', 'spelling_language'):
            self.set_language(value)
            self.adapter.invalidate_all()

    def set_language(self, code):
        if code == '':
            provider = Spelling.Provider.get_default()
            if provider == None: return
            code = provider.get_default_code()
        Spelling.Checker.get_default().set_language(code)

    def is_active(self):
        return self.adapter != None and self.adapter.get_enabled()

    def update_at_position(self, x, y):
        ''' Look up the word at (x, y) in the source view, return True if it is misspelled. '''

        self.word = None
        buffer = self.document.source_buffer
        if buffer.get_has_selection(): return False

        view = self.document.source_view
        buffer_x, buffer_y = view.window_to_buffer_coords(Gtk.TextWindowType.WIDGET, int(x), int(y))
        found, start = view.get_iter_at_location(buffer_x, buffer_y)
        if not found: return False

        if not start.starts_word():
            if not start.inside_word(): return False
            start.backward_word_start()
        end = start.copy()
        end.forward_word_end()
        if buffer.iter_has_context_class(start, 'no-spell-check'): return False

        text = buffer.get_text(start, end, False)
        if len(text) < 2 or any(char.isdigit() for char in text): return False
        if Spelling.Checker.get_default().check_word(text, -1): return False

        self.word = (start.get_offset(), end.get_offset(), text)
        return True

    def get_corrections(self):
        if self.word == None: return []
        return list(Spelling.Checker.get_default().list_corrections(self.word[2]))[:6]

    def correct(self, text):
        if self.word == None: return
        buffer = self.document.source_buffer
        start = buffer.get_iter_at_offset(self.word[0])
        end = buffer.get_iter_at_offset(self.word[1])
        buffer.begin_user_action()
        buffer.delete(start, end)
        buffer.insert(buffer.get_iter_at_offset(self.word[0]), text)
        buffer.end_user_action()

    def add_word(self):
        if self.word == None: return
        Spelling.Checker.get_default().add_word(self.word[2])
        self.adapter.invalidate_all()

    def ignore_word(self):
        if self.word == None: return
        Spelling.Checker.get_default().ignore_word(self.word[2])
        self.adapter.invalidate_all()


