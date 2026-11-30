import Foundation
import FoundationModels

struct ExampleError: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}

// Serialize calls so parallel tool invocations share one consistent handle table.
actor Bridge {
    let python: URL
    let script: URL
    let directory: URL
    var calls = 0
    var captures = 0

    init(python: URL, script: URL, directory: URL) {
        self.python = python
        self.script = script
        self.directory = directory
    }

    func invoke(_ tool: String, _ arguments: Data) throws -> String {
        calls += 1
        if tool == "capture" { captures += 1 }
        guard calls <= 24, captures <= 3 else { throw ExampleError("Model exceeded the tool-call budget") }
        let process = Process()
        process.executableURL = python
        process.arguments = [script.path, directory.path, tool]
        let input = Pipe()
        let output = Pipe()
        process.standardInput = input
        process.standardOutput = output
        process.standardError = FileHandle.standardError
        try process.run()
        try input.fileHandleForWriting.write(contentsOf: arguments)
        try input.fileHandleForWriting.close()
        let result = output.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else { throw ExampleError("MCP bridge exited during \(tool)") }
        return String(decoding: result, as: UTF8.self)
    }
}

struct Search: Tool {
    let name = "search"
    let description = "Search by concrete words from the unresolved subject, such as a condition, object or event. General workflow terms find unrelated records. Returns refs for reading."
    let bridge: Bridge
    @Generable struct Arguments { var query: String }

    func call(arguments: Arguments) async throws -> String {
        try await bridge.invoke(name, JSONSerialization.data(withJSONObject: ["query": arguments.query]))
    }
}

struct Discover: Tool {
    let name = "discover"
    let description = "Find ledger records by an exact tag such as handoff. Returns refs for reading."
    let bridge: Bridge
    @Generable struct Arguments { var tag: String }

    func call(arguments: Arguments) async throws -> String {
        try await bridge.invoke(name, JSONSerialization.data(withJSONObject: ["tag": arguments.tag]))
    }
}

struct Read: Tool {
    let name = "read"
    let description = "Open a result by its ref to read the original body, status, revision and sources. Opening a source makes its exact revision available to cite."
    let bridge: Bridge
    @Generable struct Arguments { var ref: String }

    func call(arguments: Arguments) async throws -> String {
        try await bridge.invoke(name, JSONSerialization.data(withJSONObject: ["ref": arguments.ref]))
    }
}

struct Capture: Tool {
    let name = "capture"
    let description = "Save a separate note with citations to original sources already read. Pass source refs from read. Handoffs cannot be source citations."
    let bridge: Bridge
    let eligibleRefs: [String]
    @Generable struct Arguments {
        var title: String
        var body: String
        var sources: [String]
    }

    var parameters: GenerationSchema {
        GenerationSchema(type: Arguments.self, properties: [
            .init(name: "title", type: String.self),
            .init(name: "body", type: String.self),
            .init(name: "sources", type: [String].self,
                  guides: [.element(.anyOf(eligibleRefs)), .minimumCount(1), .maximumCount(eligibleRefs.count)]),
        ])
    }

    func call(arguments: Arguments) async throws -> String {
        let payload = try JSONSerialization.data(withJSONObject: [
            "title": arguments.title, "body": arguments.body, "sources": arguments.sources,
        ])
        return try await bridge.invoke(name, payload)
    }
}

@main struct Recipient {
    static func main() async {
        do {
            try await run()
        } catch {
            FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
            exit(1)
        }
    }

    static func run() async throws {
        let arguments = CommandLine.arguments
        guard arguments.count == 4 else { throw ExampleError("Run the example with python examples/apple/run.py") }
        let directory = URL(fileURLWithPath: arguments[3], isDirectory: true)
        let bridge = Bridge(python: URL(fileURLWithPath: arguments[1]),
                            script: URL(fileURLWithPath: arguments[2]), directory: directory)
        let model = SystemLanguageModel.default
        guard model.availability == .available else {
            throw ExampleError("Apple's on-device language model is unavailable: \(model.availability)")
        }

        func stage(_ number: Int, _ tools: [any Tool], _ instructions: String, _ input: String) async throws -> String {
            try String(number).write(to: directory.appendingPathComponent("stage"), atomically: true, encoding: .utf8)
            let session = LanguageModelSession(model: model, tools: tools, instructions: instructions)
            let result = try await session.respond(to: input, options: GenerationOptions(samplingMode: .greedy))
            return result.content
        }

        func evidence(_ number: Int) throws -> String {
            let path = directory.appendingPathComponent("opened-\(number).json")
            guard FileManager.default.fileExists(atPath: path.path) else {
                throw ExampleError("Stage \(number) ended without opening a ledger record")
            }
            return try String(contentsOf: path, encoding: .utf8)
        }

        _ = try await stage(1, [Discover(bridge: bridge), Search(bridge: bridge), Read(bridge: bridge)],
            "Find and open the requested saved handoff. Return its title once read. The next step will investigate its open question.",
            "You are helping the incoming shift lead at a fictional radio observatory. Locate the outgoing shift’s saved handoff in the ledger.")
        let earlier = try evidence(1)
        _ = try await stage(2, [Search(bridge: bridge), Discover(bridge: bridge), Read(bridge: bridge)],
            "Answer only the unresolved weather question in the supplied outgoing note. Search using the event in the sentence that explicitly lacks an interval. Read the adopted source that governs that event. Stop after reading the relevant source. The next step will write the handoff.",
            "Recover the missing decision using the ledger. This is the outgoing agent’s original note, opened in the preceding step: " + earlier)
        let sources = try evidence(2)
        struct Opened: Decodable { let citation_handle: String? }
        let opened = try JSONDecoder().decode([String: Opened].self, from: Data(sources.utf8))
        let eligibleRefs = opened.values.compactMap(\.citation_handle).sorted()
        guard !eligibleRefs.isEmpty else { throw ExampleError("The model opened no citable source in stage two") }
        let prompt = try String(contentsOf: directory.appendingPathComponent("prompt.txt"), encoding: .utf8)
        let answer = try await stage(3, [Capture(bridge: bridge, eligibleRefs: eligibleRefs)],
            "You are writing a brief operational handoff. Compare the previous note with the current original source below. Write two sentences: identify what the earlier note left open, then state exactly what the current adopted decision says, preserving ALL conditions on when it applies. Use the source’s own wording for limits. Add no condition that is absent from that source. Call capture to save those sentences, citing the current original source’s citation_handle. Report the saved change.",
            prompt + "\nPreviously saved handoff retrieved from the ledger: " + earlier + "\nOriginal source records opened in the evidence check: " + sources)
        print(answer)
    }
}
