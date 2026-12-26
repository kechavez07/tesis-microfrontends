<?php

namespace Tests\Contract;

use GraphQL\Type\Definition\EnumType;
use GraphQL\Type\Definition\FieldDefinition;
use GraphQL\Type\Definition\ObjectType;
use GraphQL\Type\Definition\Type;
use GraphQL\Type\Schema;
use GraphQL\Utils\BuildSchema;
use Nuwave\Lighthouse\Schema\SchemaBuilder;
use Tests\TestCase;

/** The service against the shared contracts, mounted at /contracts as in CI. */
class BibliotecaContractTest extends TestCase
{
    private function contract(string $path): string
    {
        $file = "/contracts/{$path}";
        $this->assertFileExists($file, 'run the contract tests with -v "$PWD/contracts:/contracts"');

        return (string) file_get_contents($file);
    }

    public function test_the_served_schema_is_the_one_in_the_contract(): void
    {
        $contract = BuildSchema::build($this->contract('graphql/biblioteca.graphql'));
        $served = app(SchemaBuilder::class)->schema();

        $this->assertSame($this->shape($contract), $this->shape($served));
    }

    public function test_the_error_messages_are_the_ones_in_the_catalogue(): void
    {
        $catalogue = json_decode($this->contract('graphql/errores.json'), true, flags: JSON_THROW_ON_ERROR);
        $expected = array_intersect_key($catalogue['mensajes'], array_flip($catalogue['modulos']['biblioteca']));
        $actual = constant('App\GraphQL\ErrorCatalog::MESSAGES');
        ksort($expected);
        ksort($actual);

        $this->assertSame($expected, $actual);
    }

    /** Names, types, arguments and defaults; server directives and descriptions do not count. */
    private function shape(Schema $schema): array
    {
        $types = [];

        // Only what an operation can reach: Lighthouse also declares helper types of its own.
        $pending = array_filter([$schema->getQueryType(), $schema->getMutationType(), $schema->getSubscriptionType()]);

        while ($type = array_pop($pending)) {
            $name = $type->name;

            if (isset($types[$name]) || in_array($name, ['String', 'Int', 'Float', 'Boolean', 'ID'], true)) {
                continue;
            }

            if ($type instanceof ObjectType) {
                foreach ($type->getFields() as $field) {
                    $pending[] = Type::getNamedType($field->getType());

                    foreach ($field->args as $arg) {
                        $pending[] = Type::getNamedType($arg->getType());
                    }
                }
            }

            $types[$name] = [
                'kind' => match (true) {
                    $type instanceof ObjectType => 'object',
                    $type instanceof EnumType => 'enum',
                    default => 'scalar',
                },
            ];

            if ($type instanceof EnumType) {
                $types[$name]['values'] = array_map(fn ($value) => $value->name, $type->getValues());
            }

            if ($type instanceof ObjectType) {
                $types[$name]['fields'] = array_map($this->field(...), $type->getFields());
                ksort($types[$name]['fields']);
            }
        }

        ksort($types);

        return $types;
    }

    private function field(FieldDefinition $field): array
    {
        $args = [];

        foreach ($field->args as $arg) {
            $args[$arg->name] = [(string) $arg->getType(), $arg->defaultValueExists() ? $arg->defaultValue : 'none'];
        }

        ksort($args);

        return ['type' => (string) $field->getType(), 'args' => $args];
    }
}
