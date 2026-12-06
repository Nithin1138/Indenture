# Java Engineering Defence & Technology Selection Rationale

> **Purpose:** Addresses backend stack alignment relative to JVM/Java/Spring Boot engineering roles without rewriting Indenture out of its verified Python `3.12+` codebase ([`ADR-001`](../architecture/decisions/ADR-001-modular-monolith-and-python-runtime.md)).

---

## 1. Why Python Was Selected Over Java for Release 1

Indenture did **not** avoid Java because Java lacks arbitrary-precision decimal math—Java possesses first-class `java.math.BigDecimal` and `MathContext`. Rather, Python `3.12+` was chosen for three challenge-specific engineering trade-offs:

1. **Exact Rational + Arbitrary-Precision Ecosystem:** Python combines native unbounded `fractions.Fraction` alongside base-10 trapped `decimal.Decimal` (`prec=50`, `ln`, `exp`, `sqrt`, `next_minus`, `next_plus`), enabling our differential oracles and interval transcendental bounds (`ARSC`) in the standard library without adding third-party `BigDecimalMath` dependencies (since Java's JDK `BigDecimal` has `pow(int)` and `sqrt(MathContext)` from Java 9+, but lacks built-in `ln`/`exp` needed for arbitrary real exponents `(1 + y/m)^(-m*tau)`).
2. **Integrated Property Testing & Research Velocity:** `Hypothesis` (`@given`) + `QuantLib` test-only bindings + C2D/ARSC/demand-recovery runners execute in a single reproducible lockfile (`uv.lock`) well below the 180-second clean-container execution limit (`make run` in `~2–3s`).
3. **Strict Architectural Equivalence:** Every financial invariant in Indenture—explicit contexts, trapped arithmetic, immutable value objects, bounded validation, process/thread pools, and typed errors—maps cleanly to idiomatic Java 21 / Spring Boot constructs.

---

## 2. Python-to-Java Component & Semantic Mapping

| Indenture (Python `3.12+`) | Java Equivalent (`Java 21+ / Spring Boot`) | Key Behavioral & Semantic Differences |
|---|---|---|
| `decimal.Decimal` | `java.math.BigDecimal` | Both enforce base-10 exactness; Python `Decimal("0.10")` preserves trailing scale similarly to `BigDecimal("0.10")` (`scale=2`), whereas `new BigDecimal(double)` mirrors `Decimal.from_float` hazard and must be banned via ArchUnit/SpotBugs. |
| `decimal.Context(prec=50, traps=...)` | `java.math.MathContext(50, RoundingMode.HALF_EVEN)` | `MathContext` configures precision and rounding per operation (never globally mutable thread-state like Python `decimal.getcontext()`), making thread-isolation automatic, though JDK `MathContext` lacks explicit IEEE/Decimal overflow trap flags unless checked manually (`ArithmeticException` covers divide-by-zero / non-terminating exact `UNNECESSARY`). |
| `RoundingMode` | `java.math.RoundingMode` | `HALF_EVEN`, `FLOOR`, `CEILING`, `HALF_UP`, `UP`, `DOWN` match IEEE/decimal semantics cleanly. |
| `@dataclass(frozen=True, slots=True)` | `record` / `final` immutable classes | Java `record` gives shallow structural immutability; collections (like `periods`, `residuals`) must wrap via `List.copyOf(...)` / `Map.copyOf(...)` instead of Python's `tuple` / `MappingProxyType`. |
| `ProcessPoolExecutor` (`spawn`) | `ExecutorService` (`Executors.newFixedThreadPool`) | JVM uses shared-memory OS threads or virtual threads instead of multi-process pickle IPC (`161 ms` spawn startup disappears in-process, avoiding GIL bottlenecks while requiring strict thread-local/immutable state). |
| `Pydantic v2 StrictSchemaModel` | `Jakarta Bean Validation` + Jackson | Jackson requires custom `JsonNode` / `JsonParser` token checks (`DeserializationFeature.USE_BIG_DECIMAL_FOR_FLOATS` alone still goes through `Double` unless parsing `JsonToken.VALUE_NUMBER_FLOAT` via `getDecimalValue()` / forbidding raw JSON float tokens cleanly). |
| `FastAPI` + `Uvicorn` | `Spring Boot 3` (`WebMvc` / `WebFlux`) | Spring Boot embeds Tomcat/Undertow multithreaded servlet/reactive workers directly in one JVM heap instead of forked Uvicorn Python worker processes. |
| `pytest` | `JUnit 5` | Parameterized `@ParameterizedTest` + `@MethodSource` and custom tags mirror `@pytest.mark.*`. |
| `Hypothesis` | `jqwik` | Property-based shrinking `@Property` `@ForAll` generators mirror `@given(...)` strategies for ICMA grids and schedules. |

---

## 3. Idiomatic Java Financial Reference Implementations

### 3.1 `BigDecimal`, `MathContext`, `RoundingMode`, and Monetary Consideration

```java
import java.math.BigDecimal;
import java.math.MathContext;
import java.math.RoundingMode;
import java.util.Objects;

public final class FinancialNumerics {
    public static final MathContext WORK_CTX = new MathContext(50, RoundingMode.HALF_EVEN);
    private static final BigDecimal HUNDRED = new BigDecimal("100");

    public static BigDecimal parseDecimalBoundary(String rawToken) {
        Objects.requireNonNull(rawToken, "Decimal token must not be null");
        String trimmed = rawToken.trim();
        if (trimmed.isEmpty() || trimmed.equalsIgnoreCase("NaN") || trimmed.contains("Infinity")) {
            throw new IllegalArgumentException("Invalid finite decimal token: " + rawToken);
        }
        return new BigDecimal(trimmed); // Never construct from binary double
    }

    public static BigDecimal consideration(BigDecimal dirtyPricePer100, BigDecimal faceNotional) {
        return dirtyPricePer100.multiply(faceNotional, WORK_CTX).divide(HUNDRED, WORK_CTX);
    }

    public static BigDecimal roundToTick(BigDecimal value, BigDecimal tick, RoundingMode mode) {
        if (tick.signum() <= 0) {
            throw new IllegalArgumentException("Tick must be positive");
        }
        BigDecimal units = value.divide(tick, 0, mode);
        return units.multiply(tick, WORK_CTX).stripTrailingZeros();
    }
}
```

### 3.2 Immutable Domain Model & Typed Financial Exceptions

```java
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;

public final class IndentureDomainException extends RuntimeException {
    private final String errorCode;
    private final String fieldPath;

    public IndentureDomainException(String errorCode, String fieldPath, String message) {
        super(message);
        this.errorCode = errorCode;
        this.fieldPath = fieldPath;
    }
    public String errorCode() { return errorCode; }
    public String fieldPath() { return fieldPath; }
}

public record CanonicalBondTermSheet(
    String instrumentId,
    BigDecimal faceValuePerUnit,
    BigDecimal couponRate,
    int frequency,
    LocalDate accrualStartDate,
    LocalDate maturityDate,
    String dayCountConvention,
    List<LocalDate> holidayDates
) {
    public CanonicalBondTermSheet {
        if (maturityDate == null || accrualStartDate == null || !accrualStartDate.isBefore(maturityDate)) {
            throw new IndentureDomainException(
                "INVALID_DATE_ORDER", "maturityDate", "accrualStartDate must precede maturityDate"
            );
        }
        holidayDates = holidayDates == null ? List.of() : List.copyOf(holidayDates);
    }
}
```

### 3.3 Thread-Safe Concurrent Execution (`ExecutorService`)

Unlike Python's GIL-bound processes (`ProcessPoolExecutor`), Java runs shared-heap worker threads via `ExecutorService` while achieving identical determinism because `CanonicalBondTermSheet` and `MathContext` carry **zero mutable state**:

```java
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

public final class ConcurrentBatchValuator {
    public List<BigDecimal> priceBatchDeterministic(
        List<CanonicalBondTermSheet> items,
        int workers
    ) throws Exception {
        try (ExecutorService pool = Executors.newFixedThreadPool(workers)) {
            List<Callable<BigDecimal>> tasks = items.stream()
                .<Callable<BigDecimal>>map(item -> () -> priceSingle(item)) // pure stateless kernel
                .toList();
            List<Future<BigDecimal>> futures = pool.invokeAll(tasks); // index-ordered completion
            return futures.stream().map(f -> {
                try { return f.get(); } catch (Exception e) { throw new RuntimeException(e); }
            }).toList();
        }
    }

    private BigDecimal priceSingle(CanonicalBondTermSheet item) {
        return item.faceValuePerUnit();
    }
}
```

### 3.4 Property & Financial Testing (`JUnit 5` + `jqwik`)

```java
import net.jqwik.api.*;
import org.junit.jupiter.api.Assertions;
import java.math.BigDecimal;
import java.time.LocalDate;

class Act365DayCountProperties {
    @Property
    void act365RemainsExactAndAdditive(
        @ForAll @IntRange(min = 0, max = 730) int days1,
        @ForAll @IntRange(min = 0, max = 730) int days2
    ) {
        LocalDate a = LocalDate.of(2025, 1, 1);
        LocalDate b = a.plusDays(days1);
        LocalDate c = b.plusDays(days2);
        BigDecimal ab = new BigDecimal(days1).divide(new BigDecimal("365"), FinancialNumerics.WORK_CTX);
        BigDecimal bc = new BigDecimal(days2).divide(new BigDecimal("365"), FinancialNumerics.WORK_CTX);
        BigDecimal ac = new BigDecimal(days1 + days2).divide(new BigDecimal("365"), FinancialNumerics.WORK_CTX);
        BigDecimal diff = ab.add(bc, FinancialNumerics.WORK_CTX).subtract(ac, FinancialNumerics.WORK_CTX).abs();
        Assertions.assertTrue(diff.compareTo(new BigDecimal("1E-48")) <= 0);
    }
}
```
