# Connected Java Examples

## Scope

The complete example below updates one stored forecast value. Each Java block is one source file, with package declarations showing source dependencies. The Controller calls the use case through its input contract, which the service implements; the service owns the transaction; the public repository owns its input and result; the JPA implementation owns Entity access and conversion.

Use these roles when the task needs them. This CRUD example has no business rule requiring a separate domain twin, Mapper, or extra Adapter. It still has a UseCase interface, because that input contract is what the Controller depends on.

The sections after the complete example are excerpts for narrower cases: a business rule with a guarded write, a provider conversion, and a query result conversion.

## HTTP input and service input

### UpdateForecastRequest.java

~~~java
package example.weather.controller.model;

import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.annotation.JsonProperty;
import example.weather.service.model.UpdateForecastRequestDto;
import jakarta.validation.constraints.NotNull;
import java.math.BigDecimal;

public class UpdateForecastRequest {

    @NotNull
    private final BigDecimal temperature;

    @JsonCreator
    public UpdateForecastRequest(
        @JsonProperty("temperature") final BigDecimal temperature
    ) {
        this.temperature = temperature;
    }

    public UpdateForecastRequestDto toDto(final Long forecastId) {
        return UpdateForecastRequestDto.of(forecastId, temperature);
    }
}
~~~

### UpdateForecastRequestDto.java

~~~java
package example.weather.service.model;

import java.math.BigDecimal;
import lombok.Getter;
import lombok.RequiredArgsConstructor;

@Getter
@RequiredArgsConstructor(staticName = "of")
public class UpdateForecastRequestDto {

    private final Long forecastId;
    private final BigDecimal temperature;
}
~~~

## Public repository contract

### ForecastRepository.java

~~~java
package example.weather.repository;

import example.weather.repository.model.ForecastResultDto;
import example.weather.repository.model.SaveForecastRequestDto;

public interface ForecastRepository {

    ForecastResultDto update(SaveForecastRequestDto request);
}
~~~

### SaveForecastRequestDto.java

~~~java
package example.weather.repository.model;

import java.math.BigDecimal;
import lombok.Getter;
import lombok.RequiredArgsConstructor;

@Getter
@RequiredArgsConstructor(staticName = "of")
public class SaveForecastRequestDto {

    private final Long forecastId;
    private final BigDecimal temperature;
}
~~~

### ForecastResultDto.java

~~~java
package example.weather.repository.model;

import java.math.BigDecimal;
import lombok.Getter;
import lombok.RequiredArgsConstructor;

@Getter
@RequiredArgsConstructor(staticName = "of")
public class ForecastResultDto {

    private final Long forecastId;
    private final BigDecimal temperature;
}
~~~

### ForecastNotFoundException.java

~~~java
package example.weather.repository;

public class ForecastNotFoundException extends RuntimeException {

    public ForecastNotFoundException(final Long forecastId) {
        super("Forecast not found: " + forecastId);
    }
}
~~~

The repository's public types have no JPA or QueryDSL dependency. The normal API exception handler can translate this absence to its own HTTP contract.

## JPA implementation

### ForecastJpaEntity.java

~~~java
package example.weather.repository.jpa.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

@Entity
@Table(name = "weather_forecast")
@Getter
@Setter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class ForecastJpaEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false)
    private BigDecimal temperature;
}
~~~

### ForecastSpringDataRepository.java

~~~java
package example.weather.repository.jpa;

import example.weather.repository.jpa.model.ForecastJpaEntity;
import org.springframework.data.jpa.repository.JpaRepository;

public interface ForecastSpringDataRepository
    extends JpaRepository<ForecastJpaEntity, Long> {
}
~~~

### JpaForecastRepository.java

~~~java
package example.weather.repository.jpa;

import example.weather.repository.ForecastNotFoundException;
import example.weather.repository.ForecastRepository;
import example.weather.repository.jpa.model.ForecastJpaEntity;
import example.weather.repository.model.ForecastResultDto;
import example.weather.repository.model.SaveForecastRequestDto;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Repository;

@Repository
@RequiredArgsConstructor
public class JpaForecastRepository implements ForecastRepository {

    private final ForecastSpringDataRepository forecasts;

    @Override
    public ForecastResultDto update(final SaveForecastRequestDto request) {
        final ForecastJpaEntity entity = forecasts
            .findById(request.getForecastId())
            .orElseThrow(() -> new ForecastNotFoundException(request.getForecastId()));

        entity.setTemperature(request.getTemperature());
        final ForecastJpaEntity saved = forecasts.save(entity);

        return ForecastResultDto.of(saved.getId(), saved.getTemperature());
    }
}
~~~

Entity access and value mapping stay here. ForecastResultDto does not declare from(ForecastJpaEntity), and the Entity does not accept a DTO.

## Application flow and result

### UpdateForecastUseCase.java

~~~java
package example.weather.service;

import example.weather.service.model.UpdateForecastRequestDto;
import example.weather.service.model.UpdateForecastResultDto;

public interface UpdateForecastUseCase {

    UpdateForecastResultDto update(UpdateForecastRequestDto request);
}
~~~

The Controller depends on this narrow input contract, and ForecastService implements it. It names one use case rather than copying the service's whole method set.

### ForecastService.java

~~~java
package example.weather.service;

import example.weather.repository.ForecastRepository;
import example.weather.repository.model.ForecastResultDto;
import example.weather.repository.model.SaveForecastRequestDto;
import example.weather.service.model.UpdateForecastRequestDto;
import example.weather.service.model.UpdateForecastResultDto;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@RequiredArgsConstructor
public class ForecastService implements UpdateForecastUseCase {

    private final ForecastRepository forecasts;

    @Override
    @Transactional
    public UpdateForecastResultDto update(final UpdateForecastRequestDto request) {
        final SaveForecastRequestDto storageRequest = SaveForecastRequestDto.of(
            request.getForecastId(),
            request.getTemperature()
        );
        final ForecastResultDto stored = forecasts.update(storageRequest);
        return UpdateForecastResultDto.from(stored);
    }
}
~~~

### UpdateForecastResultDto.java

~~~java
package example.weather.service.model;

import example.weather.repository.model.ForecastResultDto;
import java.math.BigDecimal;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.RequiredArgsConstructor;

@Getter
@RequiredArgsConstructor(access = AccessLevel.PRIVATE)
public class UpdateForecastResultDto {

    private final Long forecastId;
    private final BigDecimal temperature;

    public static UpdateForecastResultDto from(final ForecastResultDto result) {
        return new UpdateForecastResultDto(result.getForecastId(), result.getTemperature());
    }
}
~~~

When actual business rules exist, this service invokes a plain business object or Policy before preparing the storage request. Authorization and execution time are established at the application boundary when that operation requires them. Those responsibilities do not move to the JPA Entity.

## HTTP output

### ForecastResponse.java

~~~java
package example.weather.controller.model;

import example.weather.service.model.UpdateForecastResultDto;
import java.math.BigDecimal;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.RequiredArgsConstructor;

@Getter
@RequiredArgsConstructor(access = AccessLevel.PRIVATE)
public class ForecastResponse {

    private final Long forecastId;
    private final BigDecimal temperature;

    public static ForecastResponse from(final UpdateForecastResultDto result) {
        return new ForecastResponse(result.getForecastId(), result.getTemperature());
    }
}
~~~

### ForecastController.java

~~~java
package example.weather.controller;

import example.weather.controller.model.ForecastResponse;
import example.weather.controller.model.UpdateForecastRequest;
import example.weather.service.UpdateForecastUseCase;
import example.weather.service.model.UpdateForecastResultDto;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequiredArgsConstructor
public class ForecastController {

    private final UpdateForecastUseCase updateForecast;

    @PatchMapping("/forecasts/{forecastId}")
    public ForecastResponse update(
        @PathVariable("forecastId") final Long forecastId,
        @Valid @RequestBody final UpdateForecastRequest request
    ) {
        final UpdateForecastResultDto result = updateForecast.update(request.toDto(forecastId));
        return ForecastResponse.from(result);
    }
}
~~~

## Business rule and guarded write

The forecast example has no rule. This flow has one: a coupon can be redeemed once, before it expires, and two requests can try to redeem the same coupon at the same moment. The blocks are excerpts without package lines; where the business object sits follows the project's layout.

### Coupon.java

~~~java
@Getter
public final class Coupon {

    private final Long couponId;
    private final Instant expiresAt;
    private final Long redeemedBy;
    private final Instant redeemedAt;

    private Coupon(
        final Long couponId,
        final Instant expiresAt,
        final Long redeemedBy,
        final Instant redeemedAt
    ) {
        this.couponId = couponId;
        this.expiresAt = expiresAt;
        this.redeemedBy = redeemedBy;
        this.redeemedAt = redeemedAt;
    }

    public static Coupon restore(
        final Long couponId,
        final Instant expiresAt,
        final Long redeemedBy,
        final Instant redeemedAt
    ) {
        return new Coupon(couponId, expiresAt, redeemedBy, redeemedAt);
    }

    public Coupon redeem(final Long memberId, final Instant redeemedAt) {
        if (this.redeemedAt != null) {
            throw new CouponAlreadyRedeemedException(couponId);
        }
        if (!redeemedAt.isBefore(expiresAt)) {
            throw new CouponExpiredException(couponId);
        }
        return new Coupon(couponId, expiresAt, memberId, redeemedAt);
    }
}
~~~

Coupon owns the rule and knows nothing about storage. `restore` rebuilds existing state, and `redeem` returns the state after the operation instead of assigning fields in place.

### CouponService.java

~~~java
@Service
@RequiredArgsConstructor
public class CouponService implements RedeemCouponUseCase {

    private final CouponRepository coupons;
    private final Clock clock;

    @Override
    @Transactional
    public RedeemCouponResultDto redeem(final RedeemCouponRequestDto request) {
        final CouponResultDto stored = coupons.getById(request.getCouponId());
        final Coupon coupon = Coupon.restore(
            stored.getCouponId(),
            stored.getExpiresAt(),
            stored.getRedeemedBy(),
            stored.getRedeemedAt()
        );

        final Coupon redeemed = coupon.redeem(request.getMemberId(), clock.instant());

        final boolean stillUnredeemed = coupons.saveRedemptionIfUnredeemed(
            SaveCouponRedemptionRequestDto.of(
                redeemed.getCouponId(),
                redeemed.getRedeemedBy(),
                redeemed.getRedeemedAt()
            )
        );
        if (!stillUnredeemed) {
            throw new CouponAlreadyRedeemedException(redeemed.getCouponId());
        }
        return RedeemCouponResultDto.of(redeemed.getCouponId(), redeemed.getRedeemedAt());
    }
}
~~~

The service turns stored values into the business object, asks it, and passes the resulting values back through the repository contract, which still exchanges DTOs. The reference time is established here, once, and passed in.

### CouponRepository.java

~~~java
public interface CouponRepository {

    CouponResultDto getById(Long couponId);

    /** Stores the redemption only while the coupon is still unredeemed, and returns whether it was stored. */
    boolean saveRedemptionIfUnredeemed(SaveCouponRedemptionRequestDto request);
}
~~~

### CouponSpringDataRepository.java

~~~java
public interface CouponSpringDataRepository
    extends JpaRepository<CouponJpaEntity, Long> {

    @Modifying(flushAutomatically = true, clearAutomatically = true)
    @Query("""
        update CouponJpaEntity coupon
           set coupon.redeemedBy = :memberId,
               coupon.redeemedAt = :redeemedAt
         where coupon.id = :couponId
           and coupon.redeemedAt is null
        """)
    int updateRedemptionIfUnredeemed(
        @Param("couponId") Long couponId,
        @Param("memberId") Long memberId,
        @Param("redeemedAt") Instant redeemedAt
    );
}
~~~

### JpaCouponRepository.java

~~~java
@Override
public boolean saveRedemptionIfUnredeemed(final SaveCouponRedemptionRequestDto request) {
    final int changedRows = coupons.updateRedemptionIfUnredeemed(
        request.getCouponId(),
        request.getMemberId(),
        request.getRedeemedAt()
    );
    return changedRows == 1;
}
~~~

The `WHERE` clause repeats the state the decision read. Of two requests that both passed `redeem`, only one stores its redemption; the other changes zero rows, and the service reports the same business failure the rule would have. The query clears the persistence context because the Entity loaded for the read no longer matches the row. With `@Version` as the guard instead, this method would load the Entity, assign the values, and flush.

## Provider conversion

This excerpt belongs inside a provider implementation. The protocol client exists only if it already has a separate communication responsibility; a small provider implementation can perform the call directly.

~~~java
@Override
public NotificationDeliveryResultDto deliver(
    final NotificationDeliveryRequestDto request
) {
    final FcmProviderResponse response = client.send(
        FcmProviderRequest.of(request.getRecipient(), request.getMessage())
    );
    return NotificationDeliveryResultDto.of(response.getRequestId(), response.isAccepted());
}
~~~

The published result receives values, not FcmProviderResponse. Translate SDK failures into the integration contract's failure meanings in this implementation. Acceptance means provider acceptance, not confirmed end-user receipt. Use the configured timeout and retry policy without duplicating retries at every layer.

## Query result conversion

This excerpt belongs inside the query implementation after the authorized scope and query result have been obtained.

~~~java
if (authorizedScope.isEmpty()) {
    return List.of();
}

final List<MemberSummaryQueryRow> rows = queryFactory
    .select(Projections.constructor(MemberSummaryQueryRow.class, member.id, member.nickname))
    .from(member)
    .where(scopePredicate(authorizedScope))
    .orderBy(member.id.asc())
    .limit(request.getPageSize())
    .fetch();

return rows.stream()
    .map((MemberSummaryQueryRow row) -> MemberSummaryResultDto.of(row.getId(), row.getNickname()))
    .toList();
~~~

MemberSummaryQueryRow is internal. MemberSummaryResultDto is the public repository result and does not import that row or a QueryDSL type. A plain DTO projection can also be used directly when no internal query representation is needed. An empty authorized scope must never become an unrestricted query.

For an existing API with a required representation difference, keep that conversion in its own HTTP response or handler. Do not assume a legacy endpoint or introduce a compatibility layer into a new example.
