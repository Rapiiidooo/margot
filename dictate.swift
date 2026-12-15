// Dictation done on this Mac by Apple's speech model, one JSON line per event on the output.
// `dictate <locale> <sample rate>` transcribes mono 16-bit audio read at that rate on the input, or says the model is missing;
// `dictate --install <locale>` downloads the model, telling its progress.
import AVFoundation
import Speech

let writing = NSLock()

func tell(_ key: String, _ value: Any) {
  let line = try! JSONSerialization.data(withJSONObject: [key: value]) + Data("\n".utf8)
  writing.withLock { FileHandle.standardOutput.write(line) }
}

func fail(_ why: String) -> Never {
  tell("error", why)
  exit(1)
}

/// The page's audio, in the analyzer's format: a byte that splits a sample waits for the next read.
final class Feed: @unchecked Sendable {
  private let given: AVAudioFormat
  private let wanted: AVAudioFormat
  private let converter: AVAudioConverter
  private let sink: AsyncStream<AnalyzerInput>.Continuation
  private var rest = Data()

  init?(rate: Double, wanted: AVAudioFormat, sink: AsyncStream<AnalyzerInput>.Continuation) {
    guard let given = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: rate, channels: 1, interleaved: true),
      let converter = AVAudioConverter(from: given, to: wanted)
    else { return nil }
    (self.given, self.wanted, self.converter, self.sink) = (given, wanted, converter, sink)
  }

  func take(_ data: Data) {
    rest += data
    let whole = rest.count & ~1
    guard whole > 0 else { return }
    convert(rest.prefix(whole), end: false)
    rest = Data(rest.dropFirst(whole))
  }

  func end() {
    convert(Data(), end: true)
    sink.finish()
  }

  private func convert(_ data: Data, end: Bool) {
    let frames = AVAudioFrameCount(data.count / 2)
    let room = AVAudioFrameCount(Double(frames) * wanted.sampleRate / given.sampleRate) + 1024
    guard let input = AVAudioPCMBuffer(pcmFormat: given, frameCapacity: max(frames, 1)),
      let output = AVAudioPCMBuffer(pcmFormat: wanted, frameCapacity: room)
    else { return }
    input.frameLength = frames
    UnsafeMutableRawBufferPointer(start: input.int16ChannelData![0], count: data.count).copyBytes(from: data)
    var used = frames == 0
    var error: NSError?
    converter.convert(to: output, error: &error) { _, status in
      if used {
        status.pointee = end ? .endOfStream : .noDataNow
        return nil
      }
      used = true
      status.pointee = .haveData
      return input
    }
    if error == nil && output.frameLength > 0 { sink.yield(AnalyzerInput(buffer: output)) }
  }
}

func transcriber(for asked: String) async -> SpeechTranscriber {
  guard let locale = await SpeechTranscriber.supportedLocale(equivalentTo: Locale(identifier: asked)) else {
    fail("This Mac has no speech model for \(asked)")
  }
  return SpeechTranscriber(locale: locale, preset: .progressiveTranscription)
}

func install(_ asked: String) async {
  let module = await transcriber(for: asked)
  do {
    if let request = try await AssetInventory.assetInstallationRequest(supporting: [module]) {
      let watching = Task {
        while !Task.isCancelled {
          tell("progress", request.progress.fractionCompleted)
          try? await Task.sleep(for: .milliseconds(500))
        }
      }
      defer { watching.cancel() }
      try await request.downloadAndInstall()
    }
  } catch { fail("The speech model did not download: \(error.localizedDescription)") }
  tell("state", "installed")
}

func listen(_ asked: String, rate: Double) async {
  let module = await transcriber(for: asked)
  guard await AssetInventory.status(forModules: [module]) == .installed else {
    tell("missing", asked)
    return
  }
  let (audio, sink) = AsyncStream.makeStream(of: AnalyzerInput.self)
  guard let format = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [module]),
    let feed = Feed(rate: rate, wanted: format, sink: sink)
  else { fail("The speech model takes no audio this page sends") }
  let analyzer = SpeechAnalyzer(modules: [module])
  do {
    try await analyzer.prepareToAnalyze(in: format)
    try await analyzer.start(inputSequence: audio)
  } catch { fail("Dictation did not start: \(error.localizedDescription)") }
  let results = Task {
    for try await result in module.results { tell(result.isFinal ? "final" : "heard", String(result.text.characters)) }
  }
  FileHandle.standardInput.readabilityHandler = { handle in
    let data = handle.availableData
    if data.isEmpty {
      handle.readabilityHandler = nil
      feed.end()
    } else {
      feed.take(data)
    }
  }
  tell("state", "listening")
  do {
    try await analyzer.finalizeAndFinishThroughEndOfInput()
    try await results.value
  } catch { fail("Dictation stopped: \(error.localizedDescription)") }
}

@main
enum Dictate {
  static func main() async {
    let arguments = Array(CommandLine.arguments.dropFirst())
    if arguments.count == 2, arguments[0] == "--install" {
      await install(arguments[1])
    } else if arguments.count == 2, let rate = Double(arguments[1]), rate >= 8000 {
      await listen(arguments[0], rate: rate)
    } else {
      fail("usage: dictate <locale> <sample rate>, or dictate --install <locale>")
    }
  }
}
