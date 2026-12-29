// Local helper for macOS Vision. Input is a normalized raster on stdin.
// No path, image, or recognized string is sent to an external service.
import Foundation
import Vision

struct Region: Encodable {
    let text: String
    let x, y, w, h: Double
    let confidence: Float

    init(_ candidate: VNRecognizedText, _ box: CGRect) {
        text = String(candidate.string.prefix(240))
        x = max(0, min(1, box.minX))
        y = max(0, min(1, 1 - box.maxY))
        w = max(0, min(1 - x, box.width))
        h = max(0, min(1 - y, box.height))
        confidence = candidate.confidence
    }
}

struct Output: Encodable {
    let vector: [Float]
    let regions: [Region]
    let recognized: Bool
}

let image = FileHandle.standardInput.readDataToEndOfFile()
let handler = VNImageRequestHandler(data: image, options: [:])
let edgesOnly = CommandLine.arguments.contains("--edges")
let printRequest = VNGenerateImageFeaturePrintRequest()
if #available(macOS 14.0, *) {
    printRequest.revision = VNGenerateImageFeaturePrintRequestRevision2
}
printRequest.imageCropAndScaleOption = .scaleFill

var vector = [Float]()
if !edgesOnly, (try? handler.perform([printRequest])) != nil,
   let result = printRequest.results?.first, result.elementType == .float {
    let values = result.data.withUnsafeBytes { Array($0.bindMemory(to: Float.self)) }
    if values.count == result.elementCount && values.allSatisfy({ $0.isFinite }) {
        vector = values
    }
}

var regions = [Region]()
var recognized = false
let ocr = VNRecognizeTextRequest()
ocr.recognitionLevel = .accurate
ocr.usesLanguageCorrection = !edgesOnly
ocr.minimumTextHeight = 0.003
if #available(macOS 13.0, *) {
    ocr.revision = VNRecognizeTextRequestRevision3
    ocr.recognitionLanguages = ["ko-KR", "en-US"]
} else {
    ocr.recognitionLanguages = ["en-US"]
}
if (try? handler.perform([ocr])) != nil {
    recognized = true
    for item in (ocr.results ?? []).prefix(300) {
        if let text = item.topCandidates(1).first, text.confidence >= 0.28 {
            regions.append(Region(text, item.boundingBox))
        }
    }
}
let payload = Output(vector: vector, regions: regions, recognized: recognized)
do {
    FileHandle.standardOutput.write(try JSONEncoder().encode(payload))
} catch {
    exit(1)
}
