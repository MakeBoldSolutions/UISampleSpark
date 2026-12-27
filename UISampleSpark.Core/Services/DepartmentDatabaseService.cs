namespace UISampleSpark.Core.Services;

/// <summary>Validates department mutations and persists them through the shared EF Core context.</summary>
public sealed class DepartmentDatabaseService(Models.Data.EmployeeContext context) : IDepartmentService
{
    /// <inheritdoc />
    public async Task<DepartmentResponse> SaveAsync(
        int? id, string? name, string? description, CancellationToken cancellationToken)
    {
        string normalizedName = name?.Trim() ?? string.Empty;
        string normalizedDescription = description?.Trim() ?? string.Empty;
        if (normalizedName.Length is 0 or > 100)
            return new DepartmentResponse("Department name is required and must be at most 100 characters.");
        if (normalizedDescription.Length > 500)
            return new DepartmentResponse("Department description must be at most 500 characters.");
        if (id.HasValue && id <= 0)
            return new DepartmentResponse("Invalid department id.");

        var departments = await context.Departments.AsNoTracking()
            .ToListAsync(cancellationToken).ConfigureAwait(false);
        if (departments.Any(item => item.Id != id
            && string.Equals(item.Name, normalizedName, StringComparison.OrdinalIgnoreCase)))
            return new DepartmentResponse("A department with this name already exists.");

        Models.Data.Department? entity;
        if (id.HasValue)
        {
            entity = await context.Departments.FindAsync([id.Value], cancellationToken).ConfigureAwait(false);
            if (entity is null) return new DepartmentResponse("Department not found.");
            entity.Name = normalizedName;
            entity.Description = normalizedDescription;
            context.Departments.Update(entity);
        }
        else
        {
            entity = new Models.Data.Department { Name = normalizedName, Description = normalizedDescription };
            context.Departments.Add(entity);
        }
        await context.SaveChangesAsync(cancellationToken).ConfigureAwait(false);
        return new DepartmentResponse(new DepartmentDto
        {
            Id = entity.Id, Name = entity.Name, Description = entity.Description, Employees = []
        });
    }

    /// <inheritdoc />
    public async Task<DepartmentResponse> DeleteAsync(int id, CancellationToken cancellationToken)
    {
        Models.Data.Department? department = await context.Departments.FindAsync([id], cancellationToken).ConfigureAwait(false);
        if (department is null) return new DepartmentResponse("Department not found.");
        if (await context.Employees.AnyAsync(employee => employee.DepartmentId == id, cancellationToken).ConfigureAwait(false))
            return new DepartmentResponse("Move the department's employees to another department before deleting it.");
        context.Departments.Remove(department);
        await context.SaveChangesAsync(cancellationToken).ConfigureAwait(false);
        return new DepartmentResponse(new DepartmentDto
        {
            Id = department.Id, Name = department.Name, Description = department.Description, Employees = []
        });
    }
}
