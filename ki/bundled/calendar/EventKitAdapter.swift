import EventKit
import Foundation

struct AdapterError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

struct Recurrence: Decodable {
    let frequency: String
    let interval: Int
    let count: Int?
    let until: String?
    let weekdays: [String]?

    func rule(start: Date, timezone: TimeZone) throws -> EKRecurrenceRule {
        let frequencies: [String: EKRecurrenceFrequency] = [
            "daily": .daily, "weekly": .weekly, "monthly": .monthly, "yearly": .yearly
        ]
        guard let unit = frequencies[frequency], (1...365).contains(interval),
              count == nil || until == nil else {
            throw AdapterError("Choose a recurrence frequency, a positive interval, and at most one end condition.")
        }
        var end: EKRecurrenceEnd?
        if let count {
            guard (1...1000).contains(count) else { throw AdapterError("Occurrence count must be between 1 and 1000.") }
            end = EKRecurrenceEnd(occurrenceCount: count)
        } else if let until {
            let date = try EventRequest.parseDate(until, allDay: until.count == 10, timezone: timezone)
            guard date >= start else { throw AdapterError("The recurrence end must be on or after the event start.") }
            end = EKRecurrenceEnd(end: date)
        }
        let names: [String: EKWeekday] = [
            "SU": .sunday, "MO": .monday, "TU": .tuesday, "WE": .wednesday,
            "TH": .thursday, "FR": .friday, "SA": .saturday
        ]
        let days = try weekdays?.map { input -> EKRecurrenceDayOfWeek in
            guard let day = names[input.uppercased()] else {
                throw AdapterError("Choose a weekday from SU, MO, TU, WE, TH, FR, SA.")
            }
            return EKRecurrenceDayOfWeek(day)
        }
        if let days, !days.isEmpty {
            guard unit == .weekly else { throw AdapterError("Weekday selection is supported for weekly recurrence.") }
            return EKRecurrenceRule(recurrenceWith: unit, interval: interval, daysOfTheWeek: days,
                                    daysOfTheMonth: nil, monthsOfTheYear: nil, weeksOfTheYear: nil,
                                    daysOfTheYear: nil, setPositions: nil, end: end)
        }
        return EKRecurrenceRule(recurrenceWith: unit, interval: interval, end: end)
    }
}

struct EventRequest: Decodable {
    let request_id: String
    let calendar: String
    let title: String
    let start_datetime: String
    let end_datetime: String
    let timezone: String?
    let all_day: Bool
    let recurrence: Recurrence?

    static func parseDate(_ input: String, allDay: Bool, timezone: TimeZone) throws -> Date {
        if allDay {
            let formatter = DateFormatter()
            formatter.calendar = Calendar(identifier: .gregorian)
            formatter.locale = Locale(identifier: "en_US_POSIX")
            formatter.timeZone = timezone
            formatter.dateFormat = "yyyy-MM-dd"
            if let date = formatter.date(from: input), formatter.string(from: date) == input { return date }
        } else {
            let formatter = ISO8601DateFormatter()
            formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
            if let date = formatter.date(from: input) { return date }
            formatter.formatOptions = [.withInternetDateTime]
            if let date = formatter.date(from: input) { return date }
        }
        throw AdapterError(allDay ? "Use YYYY-MM-DD for all-day event boundaries." : "Use an ISO 8601 time with an explicit offset.")
    }

    func checked() throws -> (Date, Date, TimeZone, EKRecurrenceRule?) {
        guard !calendar.isEmpty, !request_id.isEmpty, request_id.count <= 128,
              !title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              title.count <= 500 else { throw AdapterError("Enter a calendar, title and stable request ID.") }
        let zone: TimeZone
        if let timezone {
            guard let parsed = TimeZone(identifier: timezone) else { throw AdapterError("Use an IANA time zone.") }
            zone = parsed
        } else {
            guard !all_day else { throw AdapterError("All-day events need a time zone.") }
            zone = TimeZone(secondsFromGMT: 0)!
        }
        let start = try Self.parseDate(start_datetime, allDay: all_day, timezone: zone)
        let end = try Self.parseDate(end_datetime, allDay: all_day, timezone: zone)
        guard end > start else { throw AdapterError("The event must end after it starts.") }
        return (start, end, zone, try recurrence?.rule(start: start, timezone: zone))
    }
}

@main
struct EventKitAdapter {
    @MainActor static func main() async {
        let arguments = Array(CommandLine.arguments.dropFirst())
        guard arguments.count == 3 else { exit(64) }
        let responseFile = URL(fileURLWithPath: arguments[2])
        let result: [String: Any]
        do {
            let request = try Data(contentsOf: URL(fileURLWithPath: arguments[1]))
            result = try await perform(arguments[0], request: request)
        } catch let error as AdapterError {
            result = ["error": error.message]
        } catch {
            result = ["error": "The native adapter could not complete the request."]
        }
        do {
            let data = try JSONSerialization.data(withJSONObject: result)
            try data.write(to: responseFile, options: .atomic)
        } catch { exit(74) }
    }

    @MainActor static func perform(_ action: String, request: Data) async throws -> [String: Any] {
        if action == "validate" {
            _ = try JSONDecoder().decode(EventRequest.self, from: request).checked()
            return ["status": "valid"]
        }
        if action == "status" {
            return ["authorized": EKEventStore.authorizationStatus(for: .event) == .fullAccess]
        }
        let store = EKEventStore()
        if action == "authorize" {
            if EKEventStore.authorizationStatus(for: .event) != .fullAccess {
                let granted = try await store.requestFullAccessToEvents()
                guard granted else { return ["authorized": false] }
            }
            return ["authorized": true]
        }
        guard EKEventStore.authorizationStatus(for: .event) == .fullAccess else {
            throw AdapterError("Grant Calendar access on this Mac first.")
        }
        if action == "calendars" {
            return ["calendars": store.calendars(for: .event).filter(\.allowsContentModifications).map {
                ["id": $0.calendarIdentifier, "title": $0.title, "source": $0.source.title]
            }]
        }
        guard action == "create" else { throw AdapterError("Unknown Calendar adapter operation.") }
        let input = try JSONDecoder().decode(EventRequest.self, from: request)
        let (start, end, timezone, recurrence) = try input.checked()
        guard let calendar = store.calendar(withIdentifier: input.calendar), calendar.allowsContentModifications else {
            throw AdapterError("Select a writable calendar by its local identifier.")
        }
        let event = EKEvent(eventStore: store)
        event.title = input.title
        event.calendar = calendar
        event.startDate = start
        event.endDate = end
        event.timeZone = timezone
        event.isAllDay = input.all_day
        if let recurrence { event.addRecurrenceRule(recurrence) }
        try store.save(event, span: .thisEvent, commit: true)
        guard let identifier = event.eventIdentifier,
              let verified = store.event(withIdentifier: identifier),
              verified.calendar.calendarIdentifier == input.calendar else {
            throw AdapterError("Calendar did not return a verifiable event receipt. Inspect the calendar before retrying.")
        }
        return ["event_id": identifier, "calendar": verified.calendar.calendarIdentifier]
    }
}
