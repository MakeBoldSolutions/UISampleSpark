using System.ComponentModel.DataAnnotations;
using UISampleSpark.Core.Models;

namespace UISampleSpark.UI.Pages.Garden.Employees;

/// <summary>
/// The fields a visitor can edit. <see cref="EmployeeDto"/> marks only name and state as required, so the form
/// has its own rules. They match the React app's rules.
/// </summary>
public class EmployeeForm
{
    /// <summary>The employee's full name.</summary>
    [Required(ErrorMessage = "Name is required."), StringLength(200, ErrorMessage = "Use at most 200 characters.")]
    public string? Name { get; set; }

    /// <summary>The age in years. It is nullable so that an empty field is reported as missing.</summary>
    [Required(ErrorMessage = "Age is required."), Range(18, int.MaxValue, ErrorMessage = "Employees must be at least 18.")]
    public int? Age { get; set; }

    /// <summary>The state or region.</summary>
    [Required(ErrorMessage = "State is required."), StringLength(100, ErrorMessage = "Use at most 100 characters.")]
    public string? State { get; set; }

    /// <summary>The country.</summary>
    [Required(ErrorMessage = "Country is required."), StringLength(100, ErrorMessage = "Use at most 100 characters.")]
    public string? Country { get; set; }

    /// <summary>The department's id. The page also checks that the department exists.</summary>
    [Required(ErrorMessage = "Choose a department.")]
    public int? Department { get; set; }

    /// <summary>The employee's gender. Model binding rejects values that are not in the list.</summary>
    public GenderEnum Gender { get; set; } = GenderEnum.Other;

    /// <summary>Fills the form from a saved employee.</summary>
    /// <param name="employee">The saved employee.</param>
    /// <returns>The filled form.</returns>
    public static EmployeeForm From(EmployeeDto employee)
    {
        ArgumentNullException.ThrowIfNull(employee);
        return new EmployeeForm
        {
            Name = employee.Name,
            Age = employee.Age,
            State = employee.State,
            Country = employee.Country,
            Department = (int)employee.Department,
            Gender = employee.Gender
        };
    }

    /// <summary>Copies valid values to an employee. Anything the form does not show is left as it was.</summary>
    /// <param name="employee">The employee to change.</param>
    /// <returns>The same employee.</returns>
    public EmployeeDto ApplyTo(EmployeeDto employee)
    {
        ArgumentNullException.ThrowIfNull(employee);
        employee.Name = Name!.Trim();
        employee.Age = Age!.Value;
        employee.State = State!.Trim();
        employee.Country = Country!.Trim();
        // The type is an enum for historical reasons. It also holds ids of departments added later.
        employee.Department = (EmployeeDepartmentEnum)Department!.Value;
        employee.Gender = Gender;
        return employee;
    }
}
