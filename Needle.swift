import SwiftUI

@main struct Needle: App {
  var body: some Scene {
    Window("Needle", id: "main") { Panel().onAppear { NSApp.activate(ignoringOtherApps: true) } }
      .windowResizability(.contentSize)
  }
}
final class DownloadModel: ObservableObject {
  @Published var link = ""
  @Published var conversion: Int?
  @Published var busy = false
  @Published var result = ""
  @Published var error = ""
}
struct Panel: View {
  @StateObject var model = DownloadModel()
  @AppStorage("format") var format = "mp3"
  @AppStorage("folder") var folder = NSHomeDirectory() + "/Music/Needle"
  let mint = Color(red: 0.53, green: 0.94, blue: 0.76)
  var body: some View {
    VStack(alignment: .leading, spacing: 20) {
      header
      controls
      saveButton
      status
    }.padding(28).frame(width: 510).background(Color(red: 0.08, green: 0.10, blue: 0.13))
      .preferredColorScheme(.dark)
  }
  @ViewBuilder private var header: some View {
    HStack(spacing: 14) {
      Image(systemName: "waveform.circle.fill").font(.system(size: 48)).foregroundStyle(mint)
      VStack(alignment: .leading) {
        Text("Needle").font(.system(size: 29, weight: .bold, design: .rounded))
        Text("Save audio from YouTube").foregroundStyle(.secondary)
      }
    }
  }

  @ViewBuilder private var controls: some View {
    VStack(alignment: .leading, spacing: 9) {
      Text("VIDEO LINK").font(.caption.bold()).tracking(1.4)
      HStack {
        TextField("Paste a YouTube or YouTube Music link", text: $model.link).textFieldStyle(
          .plain)
        Button("Paste") { model.link = NSPasteboard.general.string(forType: .string) ?? "" }
      }.padding(12).background(.white.opacity(0.08), in: RoundedRectangle(cornerRadius: 10))
      HStack {
        Text("Format")
        Spacer()
        Picker("", selection: $format) {
          Text("MP3").tag("mp3")
          Text("M4A").tag("m4a")
        }.pickerStyle(.segmented).frame(width: 160)
      }.padding(.top, 8)
      Divider()
      HStack {
        Image(systemName: "folder").foregroundStyle(mint)
        Text((folder as NSString).abbreviatingWithTildeInPath).lineLimit(1).truncationMode(
          .middle
        ).help(folder)
        Spacer()
        Button("Change…") {
          let panel = NSOpenPanel()
          panel.canChooseFiles = false
          panel.canChooseDirectories = true
          panel.canCreateDirectories = true
          if panel.runModal() == .OK, let selectedFolder = panel.url {
            folder = selectedFolder.path
          }
        }
      }
    }.disabled(model.busy)
  }

  @ViewBuilder private var saveButton: some View {
    Button(action: save) {
      HStack {
        if model.busy {
          ProgressView().controlSize(.small)
        } else {
          Image(systemName: "arrow.down.to.line")
        }
        Text(model.busy ? (model.conversion == nil ? "Downloading…" : "Converting…") : "Save audio")
          .bold()
      }.frame(maxWidth: .infinity).padding(13).background(
        mint, in: RoundedRectangle(cornerRadius: 10)
      ).foregroundStyle(.black).contentShape(Rectangle())
    }.buttonStyle(.plain).disabled(model.busy || model.link.isEmpty).opacity(
      model.link.isEmpty ? 0.65 : 1)
  }

  @ViewBuilder private var status: some View {
    if model.busy, let percent = model.conversion {
      VStack(spacing: 6) {
        HStack {
          Text("Converting to " + format.uppercased())
          Spacer()
          if percent >= 0 { Text(String(percent) + "%").monospacedDigit() }
        }
        if percent >= 0 {
          ProgressView(value: Double(percent), total: 100).tint(mint)
        } else {
          ProgressView().progressViewStyle(.linear)
        }
      }
    } else if !model.result.isEmpty {
      HStack {
        Image(systemName: "checkmark.circle.fill").foregroundStyle(mint)
        Text(URL(fileURLWithPath: model.result).lastPathComponent).lineLimit(1).truncationMode(
          .middle)
        Spacer()
        Button("Show in Finder") {
          NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: model.result)])
        }
      }
    } else if !model.error.isEmpty {
      Text(model.error).foregroundStyle(.orange).textSelection(.enabled).fixedSize(
        horizontal: false, vertical: true)
    } else {
      Text("Only save audio you have permission to download.").font(.caption).foregroundStyle(
        .secondary)
    }
  }

  private func save() {
    guard !model.busy else { return }
    model.conversion = nil
    model.busy = true
    model.error = ""
    model.result = ""
    let root = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources")
    let process = Process()
    let pipe = Pipe()
    process.executableURL = root.appendingPathComponent("env/bin/python")
    process.arguments = [
      "-I", "-B", root.appendingPathComponent("save.py").path, "--progress", "--", model.link, format,
      folder,
    ]
    process.standardOutput = pipe
    DispatchQueue.global().async {
      do {
        try process.run()
        var pending = Data()
        var messages = [String]()
        // Pipe reads may split a line, including in the middle of a UTF-8 filename.
        while true {
          let chunk = pipe.fileHandleForReading.availableData
          if chunk.isEmpty { break }
          pending.append(chunk)
          while let newline = pending.firstIndex(of: 10) {
            let line = String(decoding: pending[..<newline], as: UTF8.self)
            pending.removeSubrange(...newline)
            if line.hasPrefix("CONVERT ") {
              let percent = Int(line.dropFirst("CONVERT ".count)) ?? -1
              DispatchQueue.main.async { model.conversion = percent }
            } else {
              messages.append(line)
            }
          }
        }
        if !pending.isEmpty { messages.append(String(decoding: pending, as: UTF8.self)) }
        let output = messages.joined(separator: "\n")
        process.waitUntilExit()
        DispatchQueue.main.async {
          model.busy = false
          if process.terminationStatus == 0 && FileManager.default.fileExists(atPath: output) {
            model.result = output
          } else {
            model.error =
              output.isEmpty
              ? "Couldn’t save audio. Check the link and destination folder." : output
          }
        }
      } catch let e {
        DispatchQueue.main.async {
          model.busy = false
          self.model.error = e.localizedDescription
        }
      }
    }
  }
}
