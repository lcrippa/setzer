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
gi.require_version('Adw', '1')
from gi.repository import Adw, Gio, Gdk

import os.path

from setzer.app.service_locator import ServiceLocator
from setzer.dialogs.dialog_locator import DialogLocator


class DocumentTabs(object):
    ''' Keeps the tab bar above the editor in sync with the open
        documents of the workspace (one tab per document). '''

    def __init__(self, workspace):
        self.workspace = workspace
        self.main_window = ServiceLocator.get_main_window()
        self.tab_view = self.main_window.tab_view

        self.pages = dict()
        self.closing_pages = set()
        self.syncing = False

        self.workspace.connect('new_document', self.on_new_document)
        self.workspace.connect('document_removed', self.on_document_removed)
        self.workspace.connect('new_active_document', self.on_new_active_document)

        self.tab_view.connect('notify::selected-page', self.on_selected_page_changed)
        self.tab_view.connect('close-page', self.on_close_page)

        # Ctrl+Tab is handled by Setzer (most recently used document)
        try:
            self.tab_view.remove_shortcuts(Adw.TabViewShortcuts.CONTROL_TAB | Adw.TabViewShortcuts.CONTROL_SHIFT_TAB)
        except (AttributeError, TypeError):
            pass

    def on_new_document(self, workspace, document):
        page = self.tab_view.append(document.view)
        self.pages[document] = page
        self.update_page(document)

        document.connect('filename_change', self.on_document_changed)
        document.connect('displayname_change', self.on_document_changed)
        document.connect('modified_changed', self.on_document_changed)
        document.connect('is_root_changed', self.on_document_changed)

    def on_document_removed(self, workspace, document):
        document.disconnect('filename_change', self.on_document_changed)
        document.disconnect('displayname_change', self.on_document_changed)
        document.disconnect('modified_changed', self.on_document_changed)
        document.disconnect('is_root_changed', self.on_document_changed)

        page = self.pages.pop(document, None)
        if page == None: return

        self.syncing = True
        self.closing_pages.add(page)
        self.tab_view.close_page(page)
        self.closing_pages.discard(page)
        self.syncing = False

        self.select_active_document()

    def on_new_active_document(self, workspace, document):
        self.select_active_document()
        document.view.source_view.grab_focus()

    def select_active_document(self):
        document = self.workspace.get_active_document()
        if document in self.pages:
            self.syncing = True
            self.tab_view.set_selected_page(self.pages[document])
            self.syncing = False

    def on_selected_page_changed(self, tab_view, parameter):
        if self.syncing: return

        page = tab_view.get_selected_page()
        for document, document_page in self.pages.items():
            if document_page == page:
                if document != self.workspace.get_active_document():
                    self.workspace.set_active_document(document)
                break

    def on_document_changed(self, document, parameter=None):
        self.update_page(document)

    def update_page(self, document):
        page = self.pages.get(document, None)
        if page == None: return

        modified = '*' if document.source_buffer.get_modified() else ''
        page.set_title(document.get_basename() + modified)

        filename = document.get_filename()
        if filename != None:
            page.set_tooltip(filename.replace(os.path.expanduser('~'), '~'))
        else:
            page.set_tooltip(document.get_displayname())

        if document.get_is_root():
            page.set_indicator_icon(Gio.ThemedIcon.new('view-pin-symbolic'))
            page.set_indicator_tooltip(_('Root Document'))
        else:
            page.set_indicator_icon(None)
            page.set_indicator_tooltip('')

    def on_close_page(self, tab_view, page):
        if page in self.closing_pages:
            tab_view.close_page_finish(page, True)
            return Gdk.EVENT_STOP

        # closing goes through the workspace, which asks for confirmation
        # if there are unsaved changes and then removes the page itself
        tab_view.close_page_finish(page, False)
        for document, document_page in self.pages.items():
            if document_page == page:
                self.request_close(document)
                break
        return Gdk.EVENT_STOP

    def request_close(self, document):
        if document.source_buffer.get_modified():
            active_document = self.workspace.get_active_document()
            if document != active_document:
                previously_active_document = active_document
                self.workspace.set_active_document(document)
            else:
                previously_active_document = None

            dialog = DialogLocator.get_dialog('close_confirmation')
            dialog.run({'unsaved_document': document, 'previously_active_document': previously_active_document}, self.on_close_document_callback)
        else:
            self.workspace.remove_document(document)

    def on_close_document_callback(self, parameters):
        document = parameters['unsaved_document']

        if parameters['response'] == 0:
            self.workspace.remove_document(document)
        elif parameters['response'] == 2:
            if document.get_filename() == None:
                self.workspace.set_active_document(document)
                DialogLocator.get_dialog('save_document').run(document)
                return
            else:
                document.save_to_disk()
                self.workspace.remove_document(document)

        previous = parameters['previously_active_document']
        if previous != None and previous in self.workspace.get_all_documents():
            self.workspace.set_active_document(previous)


