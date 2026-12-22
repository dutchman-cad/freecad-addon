# SPDX-License-Identifier: Apache-2.0
"""Extension-based opening in the real FreeCAD GUI, with the public cube fixture.

FreeCAD must have been started with the fixture as a command-line argument.
FreeCADGui.open is left out on purpose: it is for macros and scene files such as
Open Inventor and VRML, and refuses STEP and STL too.
"""
import os


def check_cube(document, route):
    assert any(hasattr(obj, "Shape") and obj.isDerivedFrom("PartDesign::Body")
               and abs(obj.Shape.Volume - 1000.0) < 0.1 for obj in document.Objects), \
        route + " did not build the 1000 mm3 cube"


def run(fixture):
    import FreeCAD
    import FreeCADGui
    from PySide import QtCore, QtGui, QtWidgets

    def fail_on_dialog():
        dialog = QtWidgets.QApplication.activeModalWidget()
        if dialog is not None and not isinstance(dialog, QtWidgets.QFileDialog):
            text = " ".join(label.text() for label in dialog.findChildren(QtWidgets.QLabel))
            os.write(1, ("Unexpected dialog: " + text + "\n").encode())
            os._exit(1)

    watchdog = QtCore.QTimer()
    watchdog.timeout.connect(fail_on_dialog)
    watchdog.start(1000)

    def close(names):
        for name in list(names):
            FreeCAD.closeDocument(name)

    def new_document(before, route):
        names = set(FreeCAD.listDocuments()) - before
        assert len(names) == 1, "{}: expected one new document, got {}".format(route, len(names))
        document = FreeCAD.getDocument(names.pop())
        check_cube(document, route)
        return document

    from_command_line = new_document(set(), "Command-line argument")
    assert from_command_line.Label == fixture.stem, "Command line must name the document after the file"
    close(FreeCAD.listDocuments())

    FreeCADGui.loadFile(str(fixture))
    assert new_document(set(), "FreeCADGui.loadFile").Label == fixture.stem
    close(FreeCAD.listDocuments())

    # The events a file manager sends. With no document open, FreeCAD asks the
    # importer to insert into one that does not exist yet.
    window = FreeCADGui.getMainWindow()
    mime = QtCore.QMimeData()
    mime.setUrls([QtCore.QUrl.fromLocalFile(str(fixture))])
    rest = (QtCore.Qt.CopyAction, mime, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    for event in (QtGui.QDragEnterEvent(QtCore.QPoint(50, 50), *rest),
                  QtGui.QDropEvent(QtCore.QPointF(50, 50), *rest)):
        QtWidgets.QApplication.sendEvent(window, event)
    QtWidgets.QApplication.processEvents()
    assert new_document(set(), "Drag and drop").Label == fixture.stem
    close(FreeCAD.listDocuments())
    # File > Open and File > Import through Qt's own file dialog. The native
    # Windows and macOS dialogs cannot be driven from inside FreeCAD.
    settings = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog")
    native = settings.GetBool("DontUseNativeDialog", False)
    settings.SetBool("DontUseNativeDialog", True)

    def choose(command, dutchman_filter):
        seen = []

        def drive():
            dialog = QtWidgets.QApplication.activeModalWidget()
            if not isinstance(dialog, QtWidgets.QFileDialog):
                QtCore.QTimer.singleShot(200, drive)
                return
            filters = dialog.nameFilters()
            wanted = [f for f in filters if f.startswith("Dutchman: ") and "*.f3d" in f]
            seen.extend(wanted)
            if not wanted or "*.f3d" not in filters[0]:
                os.write(1, ("Missing file type: " + repr(filters) + "\n").encode())
                os._exit(1)
            dialog.selectNameFilter(wanted[0] if dutchman_filter else filters[0])
            dialog.setDirectory(str(fixture.parent))
            dialog.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(fixture.name)
            dialog.accept()

        QtCore.QTimer.singleShot(200, drive)
        FreeCADGui.runCommand(command)
        assert seen, command + " did not show a file dialog"

    # First the preselected "all supported" filter, then the Dutchman one.
    for dutchman_filter in (False, True):
        choose("Std_Open", dutchman_filter)
        document = new_document(set(), "File > Open")
        assert document.Label == fixture.stem
        count = len(document.Objects)
        choose("Std_Import", dutchman_filter)
        assert len(document.Objects) > count, "File > Import added nothing"
        assert len(FreeCAD.listDocuments()) == 1, "File > Import made another document"
        close(FreeCAD.listDocuments())
    settings.SetBool("DontUseNativeDialog", native)

    watchdog.stop()
    os.write(1, b"GUI open routes passed\n")
